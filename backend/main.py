from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
import httpx
import csv
import io
import os
import json
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Локальный обработчик имён", version="1.0.0")

# CORS настройки
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Конфигурация
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "mistral")

# Попытка подключения к Ollama через разные адреса
def get_ollama_url():
    """Определяет доступный URL для Ollama"""
    base_url = OLLAMA_URL
    # Если используется host.docker.internal, оставляем как есть
    # Docker Desktop должен резолвить это правильно
    # На Windows иногда нужно использовать IP хоста напрямую
    return base_url


class NameRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Имя для анализа")


class NameResponse(BaseModel):
    gender: str
    full_name: str
    corrected_input: str


async def analyze_name_with_llm(name: str) -> dict:
    """Отправляет запрос к Ollama LLM для анализа имени"""
    # Валидация имени
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Имя не может быть пустым")
    
    if len(name) > 100:
        raise HTTPException(status_code=400, detail="Имя слишком длинное (максимум 100 символов)")
    
    # Проверка на допустимые символы (буквы, пробелы, дефисы)
    if not all(c.isalpha() or c.isspace() or c == '-' for c in name):
        raise HTTPException(status_code=400, detail="Имя содержит недопустимые символы")
    
    system_prompt = """Ты — модуль анализа имён. Твоя задача — определить пол человека и официальное полное имя, если введено уменьшительное.

Возвращай ТОЛЬКО валидный JSON без каких-либо дополнительных объяснений или текста. Формат ответа:
{
  "gender": "мужской" или "женский",
  "full_name": "Официальное полное имя в именительном падеже",
  "corrected_input": "Очищенная версия введённого имени (исправление опечаток)"
}

Примеры:
Ввод: "Саша" → {"gender": "мужской", "full_name": "Александр", "corrected_input": "Саша"}
Ввод: "Маша" → {"gender": "женский", "full_name": "Мария", "corrected_input": "Маша"}
Ввод: "Алксандр" → {"gender": "мужской", "full_name": "Александр", "corrected_input": "Александр"}
Ввод: "Евгений" → {"gender": "мужской", "full_name": "Евгений", "corrected_input": "Евгений"}

Если имя неопределённое или не может быть обработано, используй:
- gender: "неопределённый"
- full_name: оригинальное имя
- corrected_input: оригинальное имя"""

    try:
        ollama_url = get_ollama_url()
        # Сначала проверяем доступность Ollama
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Проверяем доступность базового API
            try:
                health_check = await client.get(f"{ollama_url}/api/tags", timeout=5.0)
                if health_check.status_code != 200:
                    raise HTTPException(
                        status_code=503,
                        detail=f"Ollama недоступен (статус {health_check.status_code}). Проверьте подключение."
                    )
            except httpx.RequestError as e:
                raise HTTPException(
                    status_code=503,
                    detail=f"Не удаётся подключиться к Ollama по адресу {ollama_url}. Ошибка: {str(e)}. Убедитесь, что Ollama запущен локально."
                )
            
            # Отправляем запрос на анализ
            response = await client.post(
                f"{ollama_url}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": name.strip()}
                    ],
                    "stream": False
                },
                timeout=30.0
            )
            response.raise_for_status()
            result = response.json()
            
            # Извлекаем ответ из структуры Ollama
            if "message" in result and "content" in result["message"]:
                content = result["message"]["content"].strip()
                # Убираем возможные markdown блоки кода
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()
                
                return json.loads(content)
            else:
                raise HTTPException(status_code=500, detail="Неожиданный формат ответа от LLM")
                
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Таймаут при обращении к LLM")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            # Пробуем получить список моделей для диагностики
            try:
                async with httpx.AsyncClient(timeout=5.0) as check_client:
                    models_check = await check_client.get(f"{ollama_url}/api/tags")
                    if models_check.status_code == 200:
                        models_data = models_check.json()
                        available_models = [m.get("name", "") for m in models_data.get("models", [])]
                        raise HTTPException(
                            status_code=503,
                            detail=f"Модель '{OLLAMA_MODEL}' не найдена (404). Доступные модели: {', '.join(available_models) if available_models else 'нет моделей'}. Установите модель командой: ollama pull {OLLAMA_MODEL}"
                        )
            except:
                pass
            raise HTTPException(
                status_code=503, 
                detail=f"Ollama API вернул 404 для /api/chat. Проверьте: 1) Модель '{OLLAMA_MODEL}' установлена (ollama pull {OLLAMA_MODEL}), 2) Ollama запущен локально."
            )
        raise HTTPException(status_code=503, detail=f"Ошибка Ollama API: {e.response.status_code} - {str(e)}")
    except httpx.RequestError as e:
        raise HTTPException(status_code=503, detail=f"Ошибка подключения к Ollama: {str(e)}. Проверьте, что Ollama запущен локально.")
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"Ошибка парсинга JSON от LLM: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Неожиданная ошибка: {str(e)}")


@app.post("/analyze-name", response_model=NameResponse)
async def analyze_name(request: NameRequest):
    """Анализирует одно имя и возвращает пол, официальное имя и исправленную версию"""
    result = await analyze_name_with_llm(request.name)
    return NameResponse(**result)


@app.post("/analyze-csv")
async def analyze_csv(file: UploadFile = File(...)):
    """Принимает CSV файл со списком имён и возвращает CSV с результатами"""
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Файл должен быть в формате CSV")
    
    # Читаем CSV
    content = await file.read()
    try:
        content_str = content.decode('utf-8')
    except UnicodeDecodeError:
        try:
            content_str = content.decode('windows-1251')
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="Не удалось декодировать файл. Используйте UTF-8 или Windows-1251")
    
    csv_reader = csv.DictReader(io.StringIO(content_str))
    
    # Определяем колонку с именами (ищем первую колонку или колонку с именем "name" / "имя")
    fieldnames = csv_reader.fieldnames
    if not fieldnames:
        raise HTTPException(status_code=400, detail="CSV файл пуст или не содержит заголовков")
    
    name_column = None
    for col in ["name", "имя", "Name", "Имя", "NAME"]:
        if col in fieldnames:
            name_column = col
            break
    
    if not name_column:
        # Берем первую колонку
        name_column = fieldnames[0]
    
    # Обрабатываем каждое имя
    results = []
    rows = list(csv_reader)
    
    for i, row in enumerate(rows):
        name = row.get(name_column, "").strip()
        if not name:
            results.append({
                **row,
                "gender": "",
                "full_name": "",
                "corrected_input": ""
            })
        else:
            try:
                analysis = await analyze_name_with_llm(name)
                results.append({
                    **row,
                    "gender": analysis["gender"],
                    "full_name": analysis["full_name"],
                    "corrected_input": analysis["corrected_input"]
                })
            except Exception as e:
                results.append({
                    **row,
                    "gender": "ошибка",
                    "full_name": "",
                    "corrected_input": str(e)
                })
    
    # Формируем ответный CSV
    output_fieldnames = list(fieldnames) + ["gender", "full_name", "corrected_input"]
    output = io.StringIO()
    csv_writer = csv.DictWriter(output, fieldnames=output_fieldnames)
    csv_writer.writeheader()
    csv_writer.writerows(results)
    
    from fastapi.responses import Response
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=analyzed_{file.filename}"}
    )


@app.get("/")
async def root():
    """Корневой эндпоинт с информацией об API"""
    return {
        "service": "Локальный обработчик имён",
        "version": "1.0.0",
        "endpoints": {
            "analyze_name": "POST /analyze-name",
            "analyze_csv": "POST /analyze-csv",
            "health": "GET /health",
            "docs": "GET /docs"
        },
        "status": "running"
    }


@app.get("/health")
async def health():
    """Проверка работоспособности сервиса"""
    return {"status": "ok", "service": "Локальный обработчик имён"}


@app.get("/test-ollama")
async def test_ollama():
    """Тестовый эндпоинт для проверки подключения к Ollama"""
    import httpx
    ollama_url = get_ollama_url()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Проверяем /api/tags
            tags_response = await client.get(f"{ollama_url}/api/tags")
            return {
                "ollama_url": ollama_url,
                "tags_status": tags_response.status_code,
                "tags_response": tags_response.json() if tags_response.status_code == 200 else tags_response.text,
                "model_configured": OLLAMA_MODEL,
                "host_docker_internal_works": tags_response.status_code == 200
            }
    except Exception as e:
        return {
            "ollama_url": ollama_url,
            "error": str(e),
            "model_configured": OLLAMA_MODEL
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


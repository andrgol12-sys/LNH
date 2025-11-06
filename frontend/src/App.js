import React, { useState } from 'react';
import { motion } from 'framer-motion';
import axios from 'axios';
import Papa from 'papaparse';
import './App.css';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

function App() {
  const [mode, setMode] = useState('single'); // 'single' или 'csv'
  const [name, setName] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [csvData, setCsvData] = useState(null);
  const [progress, setProgress] = useState(0);

  const handleSingleName = async () => {
    if (!name.trim()) {
      setError('Пожалуйста, введите имя');
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await axios.post(`${API_URL}/analyze-name`, {
        name: name.trim()
      });
      setResult(response.data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Произошла ошибка при анализе имени');
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (event) => {
    const file = event.target.files[0];
    if (!file) return;

    if (!file.name.endsWith('.csv')) {
      setError('Пожалуйста, загрузите файл в формате CSV');
      return;
    }

    setLoading(true);
    setError(null);
    setCsvData(null);
    setProgress(0);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await axios.post(`${API_URL}/analyze-csv`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        responseType: 'blob',
        onUploadProgress: (progressEvent) => {
          const percentCompleted = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          setProgress(percentCompleted);
        }
      });

      // Парсим полученный CSV
      const text = await response.data.text();
      Papa.parse(text, {
        header: true,
        complete: (results) => {
          setCsvData(results.data);
          setProgress(100);
        },
        error: (err) => {
          setError('Ошибка при обработке CSV файла');
          console.error(err);
        }
      });
    } catch (err) {
      setError(err.response?.data?.detail || 'Произошла ошибка при обработке CSV файла');
    } finally {
      setLoading(false);
    }
  };

  const downloadCsv = () => {
    if (!csvData) return;

    const csv = Papa.unparse(csvData);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', 'analyzed_names.csv');
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="App">
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="container"
      >
        <motion.header
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2 }}
          className="header"
        >
          <h1>Локальный обработчик имён</h1>
          <p className="subtitle">Определение пола и официального имени</p>
        </motion.header>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3, duration: 0.6 }}
          className="content"
        >
          <div className="mode-selector">
            <button
              className={`mode-btn ${mode === 'single' ? 'active' : ''}`}
              onClick={() => {
                setMode('single');
                setResult(null);
                setCsvData(null);
                setError(null);
              }}
            >
              Одно имя
            </button>
            <button
              className={`mode-btn ${mode === 'csv' ? 'active' : ''}`}
              onClick={() => {
                setMode('csv');
                setResult(null);
                setCsvData(null);
                setError(null);
              }}
            >
              CSV файл
            </button>
          </div>

          {mode === 'single' ? (
            <motion.div
              key="single"
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 20 }}
              className="input-section"
            >
              <div className="input-group">
                <label htmlFor="name-input">Введите имя:</label>
                <input
                  id="name-input"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  onKeyPress={(e) => e.key === 'Enter' && handleSingleName()}
                  placeholder="Например: Саша, Маша, Александр..."
                  className="name-input"
                  disabled={loading}
                />
                <button
                  onClick={handleSingleName}
                  disabled={loading || !name.trim()}
                  className="submit-btn"
                >
                  {loading ? 'Анализ...' : 'Анализировать'}
                </button>
              </div>

              {loading && (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  className="loading-spinner"
                >
                  <div className="spinner"></div>
                  <p>Обработка имени...</p>
                </motion.div>
              )}

              {error && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  className="error-message"
                >
                  {error}
                </motion.div>
              )}

              {result && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="result-card"
                >
                  <h3>Результат анализа</h3>
                  <div className="result-grid">
                    <div className="result-item">
                      <span className="result-label">Пол:</span>
                      <span className="result-value">{result.gender}</span>
                    </div>
                    <div className="result-item">
                      <span className="result-label">Официальное имя:</span>
                      <span className="result-value">{result.full_name}</span>
                    </div>
                    <div className="result-item">
                      <span className="result-label">Исправленный ввод:</span>
                      <span className="result-value">{result.corrected_input}</span>
                    </div>
                  </div>
                </motion.div>
              )}
            </motion.div>
          ) : (
            <motion.div
              key="csv"
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 20 }}
              className="input-section"
            >
              <div className="file-upload-section">
                <label htmlFor="csv-file" className="file-label">
                  <div className="file-label-content">
                    <span>📄</span>
                    <span>Выберите CSV файл</span>
                  </div>
                  <input
                    id="csv-file"
                    type="file"
                    accept=".csv"
                    onChange={handleFileUpload}
                    disabled={loading}
                    style={{ display: 'none' }}
                  />
                </label>

                {loading && (
                  <motion.div
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="progress-container"
                  >
                    <div className="progress-bar">
                      <motion.div
                        className="progress-fill"
                        initial={{ width: 0 }}
                        animate={{ width: `${progress}%` }}
                        transition={{ duration: 0.3 }}
                      />
                    </div>
                    <p className="progress-text">Обработка: {progress}%</p>
                  </motion.div>
                )}

                {error && (
                  <motion.div
                    initial={{ opacity: 0, scale: 0.9 }}
                    animate={{ opacity: 1, scale: 1 }}
                    className="error-message"
                  >
                    {error}
                  </motion.div>
                )}

                {csvData && csvData.length > 0 && (
                  <motion.div
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="csv-results"
                  >
                    <div className="csv-header">
                      <h3>Результаты анализа ({csvData.length} записей)</h3>
                      <button onClick={downloadCsv} className="download-btn">
                        Скачать CSV
                      </button>
                    </div>
                    <div className="table-container">
                      <table className="results-table">
                        <thead>
                          <tr>
                            {Object.keys(csvData[0]).map((key) => (
                              <th key={key}>{key}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {csvData.slice(0, 100).map((row, idx) => (
                            <tr key={idx}>
                              {Object.values(row).map((value, cellIdx) => (
                                <td key={cellIdx}>{String(value)}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {csvData.length > 100 && (
                        <p className="table-note">
                          Показаны первые 100 записей. Полный файл доступен для скачивания.
                        </p>
                      )}
                    </div>
                  </motion.div>
                )}
              </div>
            </motion.div>
          )}
        </motion.div>
      </motion.div>
    </div>
  );
}

export default App;


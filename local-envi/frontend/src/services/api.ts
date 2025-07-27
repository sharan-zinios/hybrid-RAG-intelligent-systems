import axios from 'axios';

// API Configuration
const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8080';
const RAG_API_URL = process.env.REACT_APP_RAG_API_URL || 'http://localhost:8081';
const AI_INSIGHTS_API_URL = process.env.REACT_APP_AI_INSIGHTS_API_URL || 'http://localhost:8082';

// Create axios instances
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

const ragClient = axios.create({
  baseURL: RAG_API_URL,
  timeout: 30000, // Longer timeout for AI operations
  headers: {
    'Content-Type': 'application/json',
  },
});

const insightsClient = axios.create({
  baseURL: AI_INSIGHTS_API_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptors
apiClient.interceptors.request.use(
  (config) => {
    console.log(`API Request: ${config.method?.toUpperCase()} ${config.url}`);
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('API Error:', error.response?.data || error.message);
    return Promise.reject(error);
  }
);

// API Service Functions
export const apiService = {
  // Health checks
  async checkHealth() {
    const response = await apiClient.get('/health');
    return response.data;
  },

  async checkRagHealth() {
    const response = await ragClient.get('/health');
    return response.data;
  },

  async checkInsightsHealth() {
    const response = await insightsClient.get('/health');
    return response.data;
  },

  // WebSocket related
  async broadcastMessage(message: any) {
    const response = await apiClient.post('/broadcast', message);
    return response.data;
  },

  async getStats() {
    const response = await apiClient.get('/stats');
    return response.data;
  },
};

export const ragService = {
  // RAG Query
  async queryRag(query: string, options: any = {}) {
    const response = await ragClient.post('/query', {
      query,
      max_incidents: options.maxIncidents || 200,
      expand_hops: options.expandHops || 2,
      similarity_threshold: options.similarityThreshold || 0.7,
      spatial_radius_m: options.spatialRadius || 1000,
    });
    return response.data;
  },

  async getRagStats() {
    const response = await ragClient.get('/stats');
    return response.data;
  },
};

export const insightsService = {
  // Generate insights
  async generateInsight(type: 'alert' | 'prediction' | 'news' | 'funny') {
    const response = await insightsClient.post(`/generate-insight/${type}`);
    return response.data;
  },

  // Get insights
  async getInsights(limit: number = 20) {
    const response = await insightsClient.get(`/insights?limit=${limit}`);
    return response.data;
  },

  async getInsightsHealth() {
    const response = await insightsClient.get('/health');
    return response.data;
  },
};

// Utility functions
export const handleApiError = (error: any) => {
  if (error.response) {
    // Server responded with error status
    return {
      message: error.response.data?.detail || error.response.data?.message || 'Server error',
      status: error.response.status,
    };
  } else if (error.request) {
    // Network error
    return {
      message: 'Network error - please check your connection',
      status: 0,
    };
  } else {
    // Other error
    return {
      message: error.message || 'An unexpected error occurred',
      status: -1,
    };
  }
};

export default {
  apiService,
  ragService,
  insightsService,
  handleApiError,
};

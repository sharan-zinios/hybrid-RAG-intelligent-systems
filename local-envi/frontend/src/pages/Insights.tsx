import React, { useState, useEffect } from 'react';
import {
  Grid,
  Card,
  CardContent,
  Typography,
  Box,
  Chip,
  Button,
  TextField,
  InputAdornment,
  Tabs,
  Tab,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  CircularProgress,
  Alert,
  Fab,
} from '@mui/material';
import {
  Search as SearchIcon,
  Psychology as PsychologyIcon,
  Warning as AlertIcon,
  TrendingUp as PredictionIcon,
  Article as NewsIcon,
  EmojiEmotions as FunnyIcon,
  AutoAwesome as GenerateIcon,
  Refresh as RefreshIcon,
} from '@mui/icons-material';
import { motion, AnimatePresence } from 'framer-motion';
import { useWebSocket } from '../contexts/WebSocketContext';
import { format } from 'date-fns';
import axios from 'axios';

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

const TabPanel: React.FC<TabPanelProps> = ({ children, value, index }) => (
  <div hidden={value !== index}>
    {value === index && <Box sx={{ py: 3 }}>{children}</Box>}
  </div>
);

const Insights: React.FC = () => {
  const { insights } = useWebSocket();
  const [tabValue, setTabValue] = useState(0);
  const [searchTerm, setSearchTerm] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const insightTypes = [
    { label: 'All', value: 'all', icon: <PsychologyIcon /> },
    { label: 'Alerts', value: 'alert', icon: <AlertIcon /> },
    { label: 'Predictions', value: 'prediction', icon: <PredictionIcon /> },
    { label: 'News', value: 'news', icon: <NewsIcon /> },
    { label: 'Fun', value: 'funny', icon: <FunnyIcon /> },
  ];

  const getInsightIcon = (type: string) => {
    switch (type) {
      case 'alert': return <AlertIcon sx={{ color: '#f44336' }} />;
      case 'prediction': return <PredictionIcon sx={{ color: '#2196f3' }} />;
      case 'news': return <NewsIcon sx={{ color: '#4caf50' }} />;
      case 'funny': return <FunnyIcon sx={{ color: '#ff9800' }} />;
      default: return <PsychologyIcon sx={{ color: '#9c27b0' }} />;
    }
  };

  const getInsightColor = (type: string) => {
    switch (type) {
      case 'alert': return '#f44336';
      case 'prediction': return '#2196f3';
      case 'news': return '#4caf50';
      case 'funny': return '#ff9800';
      default: return '#9c27b0';
    }
  };

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'high': return '#f44336';
      case 'medium': return '#ff9800';
      case 'low': return '#4caf50';
      default: return '#9e9e9e';
    }
  };

  const filteredInsights = insights.filter(insight => {
    const matchesTab = tabValue === 0 || insight.type === insightTypes[tabValue].value;
    const matchesSearch = searchTerm === '' || 
      insight.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      insight.description.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesTab && matchesSearch;
  });

  const generateInsight = async (type: string) => {
    setIsGenerating(true);
    setError(null);
    
    try {
      const response = await axios.post(`/api/ai-insights/generate-insight/${type}`);
      // Insight will be automatically broadcasted via WebSocket
    } catch (err: any) {
      setError(`Failed to generate ${type} insight: ${err.response?.data?.detail || err.message}`);
    } finally {
      setIsGenerating(false);
    }
  };

  const statsCards = [
    {
      title: 'Total Insights',
      value: insights.length,
      color: '#2196f3',
      icon: <PsychologyIcon sx={{ fontSize: 30 }} />,
    },
    {
      title: 'Alerts',
      value: insights.filter(i => i.type === 'alert').length,
      color: '#f44336',
      icon: <AlertIcon sx={{ fontSize: 30 }} />,
    },
    {
      title: 'Predictions',
      value: insights.filter(i => i.type === 'prediction').length,
      color: '#2196f3',
      icon: <PredictionIcon sx={{ fontSize: 30 }} />,
    },
    {
      title: 'High Priority',
      value: insights.filter(i => i.priority === 'high').length,
      color: '#ff9800',
      icon: <GenerateIcon sx={{ fontSize: 30 }} />,
    },
  ];

  return (
    <Box sx={{ flexGrow: 1 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Typography variant="h4" component="h1" sx={{ fontWeight: 'bold' }}>
          AI Insights
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <TextField
            size="small"
            placeholder="Search insights..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon />
                </InputAdornment>
              ),
            }}
            sx={{ width: 250 }}
          />
        </Box>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {/* Stats Cards */}
      <Grid container spacing={3} sx={{ mb: 3 }}>
        {statsCards.map((stat, index) => (
          <Grid item xs={12} sm={6} md={3} key={stat.title}>
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.1 }}
            >
              <Card sx={{ 
                background: `linear-gradient(135deg, ${stat.color}20, ${stat.color}10)`,
                border: `1px solid ${stat.color}30`,
              }}>
                <CardContent>
                  <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <Box>
                      <Typography color="textSecondary" gutterBottom variant="body2">
                        {stat.title}
                      </Typography>
                      <Typography variant="h4" component="div" sx={{ fontWeight: 'bold', color: stat.color }}>
                        {stat.value}
                      </Typography>
                    </Box>
                    <Box sx={{ color: stat.color, opacity: 0.7 }}>
                      {stat.icon}
                    </Box>
                  </Box>
                </CardContent>
              </Card>
            </motion.div>
          </Grid>
        ))}
      </Grid>

      {/* Tabs */}
      <Card sx={{ mb: 3 }}>
        <Tabs
          value={tabValue}
          onChange={(_, newValue) => setTabValue(newValue)}
          variant="scrollable"
          scrollButtons="auto"
          sx={{ borderBottom: 1, borderColor: 'divider' }}
        >
          {insightTypes.map((type, index) => (
            <Tab
              key={type.value}
              icon={type.icon}
              label={type.label}
              iconPosition="start"
              sx={{ minHeight: 48 }}
            />
          ))}
        </Tabs>

        {/* Tab Panels */}
        {insightTypes.map((type, index) => (
          <TabPanel key={type.value} value={tabValue} index={index}>
            <AnimatePresence>
              {filteredInsights.length > 0 ? (
                <List>
                  {filteredInsights.map((insight, insightIndex) => (
                    <motion.div
                      key={`${insight.timestamp}-${insightIndex}`}
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -20 }}
                      transition={{ delay: insightIndex * 0.05 }}
                    >
                      <ListItem
                        sx={{
                          border: `1px solid ${getInsightColor(insight.type)}30`,
                          borderRadius: 2,
                          mb: 2,
                          backgroundColor: `${getInsightColor(insight.type)}10`,
                          '&:hover': {
                            backgroundColor: `${getInsightColor(insight.type)}20`,
                          },
                        }}
                      >
                        <ListItemIcon>
                          {getInsightIcon(insight.type)}
                        </ListItemIcon>
                        <ListItemText
                          primary={
                            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                              <Typography variant="h6" sx={{ fontWeight: 'bold' }}>
                                {insight.title}
                              </Typography>
                              <Chip
                                label={insight.type}
                                size="small"
                                sx={{
                                  backgroundColor: getInsightColor(insight.type),
                                  color: 'white',
                                  fontSize: '0.7rem',
                                }}
                              />
                              <Chip
                                label={insight.priority}
                                size="small"
                                variant="outlined"
                                sx={{
                                  borderColor: getPriorityColor(insight.priority),
                                  color: getPriorityColor(insight.priority),
                                  fontSize: '0.7rem',
                                }}
                              />
                              <Chip
                                label={`${Math.round(insight.confidence * 100)}% confidence`}
                                size="small"
                                variant="outlined"
                                sx={{ fontSize: '0.7rem' }}
                              />
                            </Box>
                          }
                          secondary={
                            <Box>
                              <Typography variant="body1" sx={{ mb: 1 }}>
                                {insight.description}
                              </Typography>
                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                                <Typography variant="caption" color="text.secondary">
                                  Category: {insight.category}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  {format(new Date(insight.timestamp), 'MMM dd, yyyy HH:mm')}
                                </Typography>
                              </Box>
                              {insight.data && Object.keys(insight.data).length > 0 && (
                                <Box sx={{ mt: 1, p: 1, backgroundColor: 'rgba(255, 255, 255, 0.05)', borderRadius: 1 }}>
                                  <Typography variant="caption" color="text.secondary">
                                    Key Data: {JSON.stringify(insight.data, null, 2)}
                                  </Typography>
                                </Box>
                              )}
                            </Box>
                          }
                        />
                      </ListItem>
                    </motion.div>
                  ))}
                </List>
              ) : (
                <Box sx={{ textAlign: 'center', py: 8 }}>
                  <PsychologyIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
                  <Typography variant="h6" color="text.secondary" gutterBottom>
                    No insights found
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    {searchTerm ? 'Try adjusting your search terms' : 'AI insights will appear here as they are generated'}
                  </Typography>
                </Box>
              )}
            </AnimatePresence>
          </TabPanel>
        ))}
      </Card>

      {/* Generate Insight FABs */}
      <Box sx={{ position: 'fixed', bottom: 24, right: 24, display: 'flex', flexDirection: 'column', gap: 1 }}>
        {['alert', 'prediction', 'news', 'funny'].map((type, index) => (
          <motion.div
            key={type}
            initial={{ opacity: 0, scale: 0 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: index * 0.1 }}
          >
            <Fab
              size="small"
              color="primary"
              onClick={() => generateInsight(type)}
              disabled={isGenerating}
              sx={{
                backgroundColor: getInsightColor(type),
                '&:hover': {
                  backgroundColor: getInsightColor(type),
                  filter: 'brightness(1.1)',
                },
              }}
            >
              {isGenerating ? <CircularProgress size={20} /> : getInsightIcon(type)}
            </Fab>
          </motion.div>
        ))}
      </Box>
    </Box>
  );
};

export default Insights;

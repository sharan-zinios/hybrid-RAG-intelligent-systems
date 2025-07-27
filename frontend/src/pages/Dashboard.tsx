import React, { useState, useEffect } from 'react';
import {
  Grid,
  Card,
  CardContent,
  Typography,
  Box,
  Chip,
  LinearProgress,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Paper,
  IconButton,
  Tooltip,
} from '@mui/material';
import {
  Warning as WarningIcon,
  CheckCircle as ResolvedIcon,
  Schedule as PendingIcon,
  LocationOn as LocationIcon,
  TrendingUp as TrendingUpIcon,
  TrendingDown as TrendingDownIcon,
  Refresh as RefreshIcon,
} from '@mui/icons-material';
import { motion } from 'framer-motion';
import { useWebSocket } from '../contexts/WebSocketContext';
import { format } from 'date-fns';

interface StatsCardProps {
  title: string;
  value: number;
  icon: React.ReactNode;
  color: string;
  trend?: number;
}

const StatsCard: React.FC<StatsCardProps> = ({ title, value, icon, color, trend }) => (
  <motion.div
    initial={{ opacity: 0, y: 20 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.5 }}
  >
    <Card sx={{ height: '100%', background: `linear-gradient(135deg, ${color}20, ${color}10)` }}>
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Box>
            <Typography color="textSecondary" gutterBottom variant="body2">
              {title}
            </Typography>
            <Typography variant="h4" component="div" sx={{ fontWeight: 'bold', color }}>
              {value.toLocaleString()}
            </Typography>
            {trend !== undefined && (
              <Box sx={{ display: 'flex', alignItems: 'center', mt: 1 }}>
                {trend > 0 ? (
                  <TrendingUpIcon sx={{ color: 'error.main', fontSize: 16 }} />
                ) : (
                  <TrendingDownIcon sx={{ color: 'success.main', fontSize: 16 }} />
                )}
                <Typography variant="caption" sx={{ ml: 0.5 }}>
                  {Math.abs(trend)}% vs yesterday
                </Typography>
              </Box>
            )}
          </Box>
          <Box sx={{ color, opacity: 0.7 }}>
            {icon}
          </Box>
        </Box>
      </CardContent>
    </Card>
  </motion.div>
);

const Dashboard: React.FC = () => {
  const { incidents, insights, isConnected } = useWebSocket();
  const [stats, setStats] = useState({
    total: 0,
    high: 0,
    resolved: 0,
    pending: 0,
  });

  useEffect(() => {
    // Calculate stats from incidents
    const total = incidents.length;
    const high = incidents.filter(inc => inc.severity_level === 'high').length;
    const resolved = incidents.filter(inc => inc.event_status === 'resolved').length;
    const pending = incidents.filter(inc => inc.event_status === 'pending').length;

    setStats({ total, high, resolved, pending });
  }, [incidents]);

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'high': return '#f44336';
      case 'medium': return '#ff9800';
      case 'low': return '#4caf50';
      default: return '#9e9e9e';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'resolved': return <ResolvedIcon sx={{ color: 'success.main' }} />;
      case 'pending': return <PendingIcon sx={{ color: 'warning.main' }} />;
      default: return <WarningIcon sx={{ color: 'error.main' }} />;
    }
  };

  const recentIncidents = incidents.slice(0, 10);
  const recentInsights = insights.slice(0, 5);

  return (
    <Box sx={{ flexGrow: 1 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Typography variant="h4" component="h1" sx={{ fontWeight: 'bold' }}>
          City Pulse Dashboard
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Chip
            label={`${incidents.length} Active Incidents`}
            color="primary"
            variant="outlined"
          />
          <Tooltip title="Real-time updates">
            <IconButton size="small" sx={{ color: isConnected ? 'success.main' : 'error.main' }}>
              <RefreshIcon />
            </IconButton>
          </Tooltip>
        </Box>
      </Box>

      <Grid container spacing={3}>
        {/* Stats Cards */}
        <Grid item xs={12} sm={6} md={3}>
          <StatsCard
            title="Total Incidents"
            value={stats.total}
            icon={<WarningIcon sx={{ fontSize: 40 }} />}
            color="#2196f3"
            trend={5}
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatsCard
            title="High Priority"
            value={stats.high}
            icon={<WarningIcon sx={{ fontSize: 40 }} />}
            color="#f44336"
            trend={-12}
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatsCard
            title="Resolved"
            value={stats.resolved}
            icon={<ResolvedIcon sx={{ fontSize: 40 }} />}
            color="#4caf50"
            trend={8}
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatsCard
            title="Pending"
            value={stats.pending}
            icon={<PendingIcon sx={{ fontSize: 40 }} />}
            color="#ff9800"
            trend={-3}
          />
        </Grid>

        {/* Recent Incidents */}
        <Grid item xs={12} md={8}>
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.6 }}
          >
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom sx={{ fontWeight: 'bold' }}>
                  Recent Incidents
                </Typography>
                {recentIncidents.length > 0 ? (
                  <List>
                    {recentIncidents.map((incident, index) => (
                      <motion.div
                        key={incident.id}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: index * 0.1 }}
                      >
                        <ListItem
                          sx={{
                            border: '1px solid rgba(255, 255, 255, 0.1)',
                            borderRadius: 2,
                            mb: 1,
                            '&:hover': {
                              backgroundColor: 'rgba(33, 150, 243, 0.05)',
                            },
                          }}
                        >
                          <ListItemIcon>
                            {getStatusIcon(incident.event_status)}
                          </ListItemIcon>
                          <ListItemText
                            primary={
                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                                <Typography variant="body1" sx={{ fontWeight: 500 }}>
                                  {incident.event_type}
                                </Typography>
                                <Chip
                                  label={incident.severity_level}
                                  size="small"
                                  sx={{
                                    backgroundColor: getSeverityColor(incident.severity_level),
                                    color: 'white',
                                    fontSize: '0.7rem',
                                  }}
                                />
                              </Box>
                            }
                            secondary={
                              <Box>
                                <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mt: 0.5 }}>
                                  <LocationIcon sx={{ fontSize: 14, color: 'text.secondary' }} />
                                  <Typography variant="caption" color="text.secondary">
                                    {incident.location_name}
                                  </Typography>
                                </Box>
                                <Typography variant="caption" color="text.secondary">
                                  {incident.timestamp && format(new Date(incident.timestamp), 'MMM dd, HH:mm')}
                                </Typography>
                              </Box>
                            }
                          />
                        </ListItem>
                      </motion.div>
                    ))}
                  </List>
                ) : (
                  <Box sx={{ textAlign: 'center', py: 4 }}>
                    <Typography color="text.secondary">
                      No recent incidents
                    </Typography>
                  </Box>
                )}
              </CardContent>
            </Card>
          </motion.div>
        </Grid>

        {/* AI Insights */}
        <Grid item xs={12} md={4}>
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.6 }}
          >
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom sx={{ fontWeight: 'bold' }}>
                  AI Insights
                </Typography>
                {recentInsights.length > 0 ? (
                  <List>
                    {recentInsights.map((insight, index) => (
                      <motion.div
                        key={index}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: index * 0.1 }}
                      >
                        <ListItem
                          sx={{
                            border: '1px solid rgba(255, 255, 255, 0.1)',
                            borderRadius: 2,
                            mb: 1,
                            backgroundColor: insight.type === 'alert' ? 'rgba(244, 67, 54, 0.1)' : 
                                           insight.type === 'funny' ? 'rgba(255, 152, 0, 0.1)' : 
                                           'rgba(33, 150, 243, 0.05)',
                          }}
                        >
                          <ListItemText
                            primary={
                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                                <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                  {insight.title}
                                </Typography>
                                <Chip
                                  label={insight.type}
                                  size="small"
                                  variant="outlined"
                                  sx={{ fontSize: '0.6rem' }}
                                />
                              </Box>
                            }
                            secondary={
                              <Box>
                                <Typography variant="caption" sx={{ display: 'block', mt: 0.5 }}>
                                  {insight.description}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  {insight.timestamp && format(new Date(insight.timestamp), 'MMM dd, HH:mm')}
                                </Typography>
                              </Box>
                            }
                          />
                        </ListItem>
                      </motion.div>
                    ))}
                  </List>
                ) : (
                  <Box sx={{ textAlign: 'center', py: 4 }}>
                    <Typography color="text.secondary">
                      No AI insights yet
                    </Typography>
                  </Box>
                )}
              </CardContent>
            </Card>
          </motion.div>
        </Grid>
      </Grid>
    </Box>
  );
};

export default Dashboard;

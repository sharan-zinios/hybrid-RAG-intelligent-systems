import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  AppBar,
  Toolbar,
  Typography,
  Button,
  Box,
  Chip,
  IconButton,
  Badge,
} from '@mui/material';
import {
  Dashboard as DashboardIcon,
  Insights as InsightsIcon,
  Analytics as AnalyticsIcon,
  WifiTethering as ConnectionIcon,
  WifiTetheringOff as DisconnectedIcon,
} from '@mui/icons-material';
import { useWebSocket } from '../contexts/WebSocketContext';

const Navbar: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { isConnected, insights } = useWebSocket();

  const navItems = [
    { path: '/', label: 'Dashboard', icon: <DashboardIcon /> },
    { path: '/insights', label: 'AI Insights', icon: <InsightsIcon /> },
    { path: '/analytics', label: 'Analytics', icon: <AnalyticsIcon /> },
  ];

  const unreadInsights = insights.filter(insight => 
    new Date(insight.timestamp) > new Date(Date.now() - 5 * 60 * 1000) // Last 5 minutes
  ).length;

  return (
    <AppBar 
      position="sticky" 
      sx={{ 
        background: 'linear-gradient(135deg, #1a1d3a 0%, #2c3e50 100%)',
        boxShadow: '0 4px 20px rgba(0, 0, 0, 0.3)',
      }}
    >
      <Toolbar>
        <Typography 
          variant="h5" 
          component="div" 
          sx={{ 
            flexGrow: 1, 
            fontWeight: 'bold',
            background: 'linear-gradient(45deg, #2196f3, #ff9800)',
            backgroundClip: 'text',
            WebkitBackgroundClip: 'text',
            color: 'transparent',
          }}
        >
          City Pulse
        </Typography>
        
        <Box sx={{ display: 'flex', gap: 1, mr: 2 }}>
          {navItems.map((item) => (
            <Button
              key={item.path}
              color="inherit"
              startIcon={item.icon}
              onClick={() => navigate(item.path)}
              sx={{
                borderRadius: 2,
                px: 2,
                backgroundColor: location.pathname === item.path ? 'rgba(33, 150, 243, 0.2)' : 'transparent',
                border: location.pathname === item.path ? '1px solid #2196f3' : '1px solid transparent',
                '&:hover': {
                  backgroundColor: 'rgba(33, 150, 243, 0.1)',
                  border: '1px solid rgba(33, 150, 243, 0.5)',
                },
              }}
            >
              {item.label === 'AI Insights' && unreadInsights > 0 ? (
                <Badge badgeContent={unreadInsights} color="secondary">
                  {item.label}
                </Badge>
              ) : (
                item.label
              )}
            </Button>
          ))}
        </Box>

        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Chip
            icon={isConnected ? <ConnectionIcon /> : <DisconnectedIcon />}
            label={isConnected ? 'Live' : 'Disconnected'}
            color={isConnected ? 'success' : 'error'}
            variant="outlined"
            size="small"
            sx={{
              '& .MuiChip-icon': {
                animation: isConnected ? 'pulse 2s infinite' : 'none',
              },
              '@keyframes pulse': {
                '0%': { opacity: 1 },
                '50%': { opacity: 0.5 },
                '100%': { opacity: 1 },
              },
            }}
          />
        </Box>
      </Toolbar>
    </AppBar>
  );
};

export default Navbar;

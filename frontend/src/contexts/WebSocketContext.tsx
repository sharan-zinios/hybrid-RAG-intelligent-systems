import React, { createContext, useContext, useEffect, useState, ReactNode } from 'react';
import { toast } from 'react-hot-toast';

interface WebSocketMessage {
  type: string;
  data?: any;
  timestamp?: string;
  client_id?: string;
  message?: string;
}

interface WebSocketContextType {
  isConnected: boolean;
  lastMessage: WebSocketMessage | null;
  sendMessage: (message: any) => void;
  incidents: any[];
  insights: any[];
}

const WebSocketContext = createContext<WebSocketContextType | undefined>(undefined);

export const useWebSocket = () => {
  const context = useContext(WebSocketContext);
  if (!context) {
    throw new Error('useWebSocket must be used within a WebSocketProvider');
  }
  return context;
};

interface WebSocketProviderProps {
  children: ReactNode;
}

export const WebSocketProvider: React.FC<WebSocketProviderProps> = ({ children }) => {
  const [socket, setSocket] = useState<WebSocket | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<WebSocketMessage | null>(null);
  const [incidents, setIncidents] = useState<any[]>([]);
  const [insights, setInsights] = useState<any[]>([]);

  const connectWebSocket = () => {
    try {
      // Generate a unique client ID
      const clientId = `client_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
      
      // Connect to WebSocket server
      const wsUrl = process.env.NODE_ENV === 'production' 
        ? `wss://${window.location.host}/ws/${clientId}`
        : `ws://localhost:8080/ws/${clientId}`;
      
      const ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        console.log('WebSocket connected');
        setIsConnected(true);
        setSocket(ws);
        
        // Subscribe to all incident types
        ws.send(JSON.stringify({
          type: 'subscribe',
          filters: {
            event_types: ['all'],
            severity_levels: ['all']
          }
        }));
      };

      ws.onmessage = (event) => {
        try {
          const message: WebSocketMessage = JSON.parse(event.data);
          setLastMessage(message);
          
          switch (message.type) {
            case 'connection_established':
              toast.success('Connected to City Pulse real-time updates');
              break;
              
            case 'incident_update':
              if (message.data) {
                setIncidents(prev => {
                  const updated = [...prev];
                  const index = updated.findIndex(inc => inc.id === message.data.id);
                  if (index >= 0) {
                    updated[index] = message.data;
                  } else {
                    updated.unshift(message.data);
                  }
                  return updated.slice(0, 100); // Keep only latest 100
                });
                
                // Show toast for high severity incidents
                if (message.data.severity_level === 'high') {
                  toast.error(`High Severity: ${message.data.event_type} in ${message.data.location_name}`);
                }
              }
              break;
              
            case 'ai_insight':
              if (message.data) {
                setInsights(prev => [message.data, ...prev.slice(0, 49)]); // Keep latest 50
                
                // Show insight notification
                if (message.data.type === 'alert') {
                  toast.error(message.data.title);
                } else if (message.data.type === 'funny') {
                  toast('🎉 ' + message.data.title, { icon: '😄' });
                } else {
                  toast.success(message.data.title);
                }
              }
              break;
              
            case 'system_message':
              if (message.data?.message) {
                toast(message.data.message);
              }
              break;
              
            default:
              console.log('Unknown message type:', message.type);
          }
        } catch (error) {
          console.error('Error parsing WebSocket message:', error);
        }
      };

      ws.onclose = () => {
        console.log('WebSocket disconnected');
        setIsConnected(false);
        setSocket(null);
        
        // Attempt to reconnect after 3 seconds
        setTimeout(() => {
          if (!isConnected) {
            connectWebSocket();
          }
        }, 3000);
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        toast.error('Connection error - attempting to reconnect...');
      };

    } catch (error) {
      console.error('Failed to connect WebSocket:', error);
      toast.error('Failed to connect to real-time updates');
    }
  };

  useEffect(() => {
    connectWebSocket();

    return () => {
      if (socket) {
        socket.close();
      }
    };
  }, []);

  const sendMessage = (message: any) => {
    if (socket && isConnected) {
      socket.send(JSON.stringify(message));
    } else {
      console.warn('WebSocket not connected');
    }
  };

  const value: WebSocketContextType = {
    isConnected,
    lastMessage,
    sendMessage,
    incidents,
    insights,
  };

  return (
    <WebSocketContext.Provider value={value}>
      {children}
    </WebSocketContext.Provider>
  );
};

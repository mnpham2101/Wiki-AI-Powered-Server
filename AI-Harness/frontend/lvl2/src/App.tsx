import { RouterProvider } from 'react-router-dom';
import { ThemeProvider } from '@/context/ThemeContext';
import { AuthProvider } from '@/context/AuthContext';
import { ChatProvider } from '@/context/ChatContext';
import { OverlayProvider } from '@/context/OverlayContext';
import { router } from '@/router';

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ChatProvider>
          <OverlayProvider>
            <RouterProvider router={router} />
          </OverlayProvider>
        </ChatProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;

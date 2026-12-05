import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router';
import { AskModule } from './ask/AskModule';
import { Workspace } from './shell/Workspace';
import './styles.css';

const root = document.getElementById('root');
if (!root) throw new Error('Missing application root');

// One URL per module. A new module adds its route here and its entry in modules.ts.
createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Workspace />}>
          <Route index element={<Navigate to="/ask" replace />} />
          <Route path="ask/:chatId?" element={<AskModule />} />
          <Route path="*" element={<Navigate to="/ask" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);

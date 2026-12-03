import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import { getToken } from "./api";
import AuthPage from "./pages/AuthPage";
import Library from "./pages/Library";
import Reader from "./pages/Reader";
import SearchPage from "./pages/SearchPage";
import Upload from "./pages/Upload";

function RequireAuth({ children }) {
  if (!getToken()) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<Library />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/doc/:id" element={<Reader />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

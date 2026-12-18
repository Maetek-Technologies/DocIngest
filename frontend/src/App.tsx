import { ChakraProvider } from "@chakra-ui/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import theme from "./theme";
import { ApiKeyProvider } from "./contexts/ApiKeyContext";
import { AuthProvider } from "./contexts/AuthContext";
import AppShell from "./components/layout/AppShell";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import DashboardPage from "./pages/DashboardPage";
import DocumentsPage from "./pages/DocumentsPage";
import DocumentDetailPage from "./pages/DocumentDetailPage";
import EntitiesPage from "./pages/EntitiesPage";
import EntityDetailPage from "./pages/EntityDetailPage";
import CommunitiesPage from "./pages/CommunitiesPage";
import CommunityDetailPage from "./pages/CommunityDetailPage";
import GraphSettingsPage from "./pages/GraphSettingsPage";
import SearchPage from "./pages/SearchPage";
import ConfigPage from "./pages/ConfigPage";
import LoginPage from "./pages/LoginPage";
import UsersPage from "./pages/UsersPage";
import LogsPage from "./pages/LogsPage";
import ApiKeysPage from "./pages/ApiKeysPage";
import BillingPage from "./pages/BillingPage";
import { isApiKeyRejected } from "./utils/errors";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
      // Retrying can't fix a rejected key; it only delays the error message.
      retry: (failureCount, error) =>
        !isApiKeyRejected(error) && failureCount < 3,
    },
  },
});

export default function App() {
  return (
    <ChakraProvider theme={theme}>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <ApiKeyProvider>
            <BrowserRouter>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route element={<ProtectedRoute />}>
                  <Route element={<AppShell />}>
                    <Route index element={<DashboardPage />} />
                    <Route path="documents" element={<DocumentsPage />} />
                    <Route path="documents/:id" element={<DocumentDetailPage />} />
                    <Route path="entities" element={<EntitiesPage />} />
                    <Route path="entities/:id" element={<EntityDetailPage />} />
                    <Route path="communities" element={<CommunitiesPage />} />
                    <Route path="communities/:id" element={<CommunityDetailPage />} />
                    <Route path="search" element={<SearchPage />} />
                    <Route path="config" element={<ConfigPage />} />
                    <Route path="admin/users" element={<UsersPage />} />
                    <Route path="admin/logs" element={<LogsPage />} />
                    <Route path="admin/api-keys" element={<ApiKeysPage />} />
                    <Route path="admin/billing" element={<BillingPage />} />
                    <Route path="admin/graph" element={<GraphSettingsPage />} />
                  </Route>
                </Route>
              </Routes>
            </BrowserRouter>
          </ApiKeyProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ChakraProvider>
  );
}

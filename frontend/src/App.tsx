import { Navigate, Route, Routes } from "react-router-dom";
import { Role } from "./api/client";
import { Layout } from "./components/Layout";
import { useAuth } from "./context/AuthContext";
import { AdminPage } from "./pages/AdminPage";
import { CookingSheetPage } from "./pages/CookingSheetPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ForecastsPage } from "./pages/ForecastsPage";
import { ImportCsvPage } from "./pages/ImportCsvPage";
import { KitchenLogPage } from "./pages/KitchenLogPage";
import { LoginPage } from "./pages/LoginPage";
import { MenuPage } from "./pages/MenuPage";
import { ModelsPage } from "./pages/ModelsPage";
import { StudentPage } from "./pages/StudentPage";

function homeForRole(role: Role): string {
  if (role === "student") return "/student";
  if (role === "kitchen") return "/kitchen/log";
  return "/dashboard";
}

function Protected({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading MessPulse...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeForRole(user.role)} replace />;
  return <Layout>{children}</Layout>;
}

export default function App() {
  const { user, loading } = useAuth();
  return (
    <Routes>
      <Route
        path="/login"
        element={!loading && user ? <Navigate to={homeForRole(user.role)} replace /> : <LoginPage />}
      />
      <Route
        path="/dashboard"
        element={
          <Protected roles={["admin", "manager"]}>
            <DashboardPage />
          </Protected>
        }
      />
      <Route
        path="/forecasts"
        element={
          <Protected roles={["admin", "manager"]}>
            <ForecastsPage />
          </Protected>
        }
      />
      <Route
        path="/cooking-sheet/:mealId"
        element={
          <Protected roles={["admin", "manager", "kitchen"]}>
            <CookingSheetPage />
          </Protected>
        }
      />
      <Route
        path="/kitchen/log"
        element={
          <Protected roles={["admin", "manager", "kitchen"]}>
            <KitchenLogPage />
          </Protected>
        }
      />
      <Route
        path="/menu"
        element={
          <Protected roles={["admin", "manager"]}>
            <MenuPage />
          </Protected>
        }
      />
      <Route
        path="/import"
        element={
          <Protected roles={["admin", "manager"]}>
            <ImportCsvPage />
          </Protected>
        }
      />
      <Route
        path="/models"
        element={
          <Protected roles={["admin", "manager"]}>
            <ModelsPage />
          </Protected>
        }
      />
      <Route
        path="/student"
        element={
          <Protected roles={["student"]}>
            <StudentPage />
          </Protected>
        }
      />
      <Route
        path="/admin"
        element={
          <Protected roles={["admin"]}>
            <AdminPage />
          </Protected>
        }
      />
      <Route
        path="*"
        element={
          <Navigate to={user ? homeForRole(user.role) : "/login"} replace />
        }
      />
    </Routes>
  );
}

import { Route, Routes } from "react-router-dom";
import { AppLayout } from "../layouts/AppLayout";
import { DashboardPage } from "../pages/DashboardPage";
import { WorkspacesPage } from "../pages/WorkspacesPage";
import { DocumentsPage } from "../pages/DocumentsPage";
import { IntelligencePage } from "../pages/IntelligencePage";
import { PrivacyPage } from "../pages/PrivacyPage";
import { AuditPage } from "../pages/AuditPage";
import { AgentsPage } from "../pages/AgentsPage";
import { TasksPage } from "../pages/TasksPage";
import { ResultsPage } from "../pages/ResultsPage";
import { SettingsPage } from "../pages/SettingsPage";
import { ApprovalPage } from "../pages/ApprovalPage";
import { AskPage } from "../pages/AskPage";

export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="ask" element={<AskPage />} />
        <Route path="workspaces" element={<WorkspacesPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="intelligence" element={<IntelligencePage />} />
        <Route path="privacy" element={<PrivacyPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="approvals" element={<ApprovalPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="results" element={<ResultsPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}

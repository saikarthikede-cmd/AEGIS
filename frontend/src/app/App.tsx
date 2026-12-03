import { Route, Routes } from "react-router-dom";
import { AppLayout } from "../layouts/AppLayout";
import { DashboardPage } from "../pages/DashboardPage";
import { WorkspacesPage } from "../pages/WorkspacesPage";
import { SettingsPage } from "../pages/SettingsPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";

export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="workspaces" element={<WorkspacesPage />} />
        <Route
          path="documents"
          element={
            <PlaceholderPage
              title="Documents"
              phase={2}
              description="Upload and parse PDF, DOCX and TXT locally, with page-level provenance, content hashing and processing status. Original files will remain on this machine."
            />
          }
        />
        <Route
          path="intelligence"
          element={
            <PlaceholderPage
              title="Intelligence"
              phase={3}
              description="Local chunking, embeddings and FAISS retrieval with source references and workspace isolation. Retrieval quality will be evaluated against a labelled question set."
            />
          }
        />
        <Route
          path="privacy"
          element={
            <PlaceholderPage
              title="Privacy Center"
              phase={4}
              description="Detection of PII, credentials and organization-specific identifiers, with redaction or tokenization, local-only token mappings and sanitization reports."
            />
          }
        />
        <Route
          path="agents"
          element={
            <PlaceholderPage
              title="Agent Manager"
              phase={7}
              description="Two specialised agents (Architecture & Technical Analysis, Security Analysis) with manual selection and independently scoped context."
            />
          }
        />
        <Route
          path="approvals"
          element={
            <PlaceholderPage
              title="Approval Center"
              phase={6}
              description="Exact outbound payload display, deterministic policy result, payload hash and approval bound to provider, task, agent and policy version."
            />
          }
        />
        <Route
          path="tasks"
          element={
            <PlaceholderPage
              title="Task Monitor"
              phase={7}
              description="Task and agent execution state, timings, timeouts and failure handling across the orchestration engine."
            />
          }
        />
        <Route
          path="results"
          element={
            <PlaceholderPage
              title="Results"
              phase={7}
              description="Consolidated findings with source references, validation status and contradictions. AI suggestions will never be presented as verified facts."
            />
          }
        />
        <Route
          path="audit"
          element={
            <PlaceholderPage
              title="Audit Center"
              phase={7}
              description="Metadata-only review of ingestion, privacy decisions, policy decisions, approvals, provider requests and response validation. The hash chain is already recorded."
            />
          }
        />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}

import { useEffect, useState } from "react";
import { api } from "./api/client";
import { Layout } from "./components/Layout";
import { ExecutionHistoryPage } from "./pages/ExecutionHistoryPage";
import { GeneratedTasksPage } from "./pages/GeneratedTasksPage";
import { HarborIntegrationPage } from "./pages/HarborIntegrationPage";
import { OverviewPage } from "./pages/OverviewPage";
import { QualityReportsPage } from "./pages/QualityReportsPage";
import { ReferenceSolutionsPage } from "./pages/ReferenceSolutionsPage";
import { RepoAnalyzerPage } from "./pages/RepoAnalyzerPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TaskGeneratorPage } from "./pages/TaskGeneratorPage";
import { TestValidationPage } from "./pages/TestValidationPage";
import type { PageId } from "./types/api";

export default function App() {
  const [activePage, setActivePage] = useState<PageId>("overview");
  const [exporting, setExporting] = useState(false);
  const [repoBadge, setRepoBadge] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const refreshRepoBadge = async () => {
    try {
      const ov = await api.getOverview();
      if (ov.active_repository?.baseline_commit_sha) {
        setRepoBadge(
          `${ov.active_repository.name} @ ${ov.active_repository.baseline_commit_sha.slice(0, 10)}`
        );
      } else {
        setRepoBadge(null);
      }
    } catch {
      // ignore initial boot poll errors
    }
  };

  useEffect(() => {
    refreshRepoBadge();
  }, []);

  const handleExportCollection = async () => {
    setExporting(true);
    setExportError(null);
    try {
      await api.exportCollection();
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(false);
    }
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      onExportCollection={handleExportCollection}
      exporting={exporting}
      repoBadge={repoBadge}
    >
      {exportError && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {exportError}
        </div>
      )}

      {activePage === "overview" && (
        <OverviewPage onNavigate={setActivePage} onRefreshParent={refreshRepoBadge} />
      )}
      {activePage === "analyzer" && (
        <RepoAnalyzerPage onRepoChanged={refreshRepoBadge} />
      )}
      {activePage === "generator" && (
        <TaskGeneratorPage
          onNavigate={setActivePage}
          onTasksGenerated={refreshRepoBadge}
        />
      )}
      {activePage === "tasks" && (
        <GeneratedTasksPage onTasksUpdated={refreshRepoBadge} />
      )}
      {activePage === "solutions" && (
        <ReferenceSolutionsPage onUpdated={refreshRepoBadge} />
      )}
      {activePage === "tests" && (
        <TestValidationPage onUpdated={refreshRepoBadge} />
      )}
      {activePage === "harbor" && (
        <HarborIntegrationPage onUpdated={refreshRepoBadge} />
      )}
      {activePage === "history" && <ExecutionHistoryPage />}
      {activePage === "quality" && (
        <QualityReportsPage onUpdated={refreshRepoBadge} />
      )}
      {activePage === "settings" && <SettingsPage />}
    </Layout>
  );
}

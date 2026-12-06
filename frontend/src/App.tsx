import { useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { AuthPage } from "@/pages/AuthPage";
import { ChatPage } from "@/pages/ChatPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DocumentsPage } from "@/pages/DocumentsPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { KnowledgeBasesPage } from "@/pages/KnowledgeBasesPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { AUTH_TOKEN_KEY } from "@/services/api";
import { fetchCurrentUser } from "@/services/auth";
import type { User } from "@/types/auth";
import type { NavSection } from "@/types/health";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("dashboard");
  const [selectedConversationId, setSelectedConversationId] = useState<
    string | null
  >(null);
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState<boolean>(() =>
    Boolean(localStorage.getItem(AUTH_TOKEN_KEY))
  );

  useEffect(() => {
    const token = localStorage.getItem(AUTH_TOKEN_KEY);
    if (!token) {
      return;
    }

    fetchCurrentUser()
      .then((currentUser) => {
        setUser(currentUser);
      })
      .catch(() => {
        localStorage.removeItem(AUTH_TOKEN_KEY);
        setUser(null);
      })
      .finally(() => {
        setCheckingSession(false);
      });
  }, []);

  const handleAuthenticated = (token: string, authenticatedUser: User) => {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
    setUser(authenticatedUser);
  };

  const handleLogout = () => {
    localStorage.removeItem(AUTH_TOKEN_KEY);
    setUser(null);
    setSelectedConversationId(null);
    setActiveSection("dashboard");
  };

  const handleOpenConversation = (conversationId: string) => {
    setSelectedConversationId(conversationId);
    setActiveSection("chat");
  };

  if (checkingSession) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-600">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  return (
    <AppShell
      user={user}
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      onLogout={handleLogout}
    >
      {activeSection === "dashboard" ? (
        <DashboardPage
          user={user}
          onNavigate={setActiveSection}
          onOpenConversation={handleOpenConversation}
        />
      ) : activeSection === "chat" ? (
        <ChatPage
          selectedConversationId={selectedConversationId}
          onSelectConversation={setSelectedConversationId}
        />
      ) : activeSection === "documents" ? (
        <DocumentsPage />
      ) : activeSection === "knowledge-bases" ? (
        <KnowledgeBasesPage />
      ) : activeSection === "history" ? (
        <HistoryPage onOpenConversation={handleOpenConversation} />
      ) : (
        <SettingsPage />
      )}
    </AppShell>
  );
}

export default App;

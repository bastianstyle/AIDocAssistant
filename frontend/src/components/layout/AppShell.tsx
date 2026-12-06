import {
  BookOpen,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Settings,
  ShieldCheck,
} from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";
import type { User } from "@/types/auth";
import type { NavSection } from "@/types/health";

interface AppShellProps {
  user: User;
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  onLogout: () => void;
  children: ReactNode;
}

const navItems: Array<{
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
  phase: string;
}> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, phase: "Live" },
  { id: "chat", label: "AI Chat", icon: MessageSquare, phase: "Live" },
  { id: "documents", label: "Documents", icon: FileText, phase: "Live" },
  {
    id: "knowledge-bases",
    label: "Knowledge Bases",
    icon: BookOpen,
    phase: "Live",
  },
  { id: "history", label: "History", icon: History, phase: "Live" },
  { id: "settings", label: "Settings", icon: Settings, phase: "Live" },
];

export function AppShell({
  user,
  activeSection,
  onSelectSection,
  onLogout,
  children,
}: AppShellProps) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col md:flex-row">
      <aside className="w-full md:w-64 bg-white border-b md:border-b-0 md:border-r border-slate-200 flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-blue-600 text-white flex items-center justify-center">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold leading-tight text-slate-900">
              AI Doc Assistant
            </p>
            <p className="text-xs text-slate-500">RAG Intelligence Platform</p>
          </div>
        </div>

        <nav className="p-3 flex md:flex-col gap-1 overflow-x-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectSection(item.id)}
                className={cn(
                  "flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap",
                  isActive
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                )}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                <span className="hidden md:inline-block text-[11px] text-slate-400">
                  {item.phase}
                </span>
              </button>
            );
          })}
        </nav>

        <div className="mt-auto p-4 border-t border-slate-200 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs font-semibold text-slate-800 truncate">
              {user.full_name}
            </p>
            <p className="text-[11px] text-slate-500 truncate">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title="Sign Out"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <div className="max-w-5xl mx-auto p-6 md:p-8">{children}</div>
      </main>
    </div>
  );
}

import { useState } from "react";
import {
  Activity,
  Bot,
  CalendarCheck,
  CheckCircle2,
  ClipboardList,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Phone,
  ShieldAlert,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "./hooks/useAuth";
import { LoginView } from "./components/LoginView";
import { OverviewPage } from "./pages/OverviewPage";
import { ConversationsPage } from "./pages/ConversationsPage";
import { ContactsPage } from "./pages/ContactsPage";
import { TuitionPage } from "./pages/TuitionPage";
import { SchedulesPage } from "./pages/SchedulesPage";
import { MemoryPage } from "./pages/MemoryPage";
import { AISettingsPage } from "./pages/AISettingsPage";
import { WhatsAppSettingsPage } from "./pages/WhatsAppSettingsPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { SecurityAuditPage } from "./pages/SecurityAuditPage";

export const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "conversations", label: "Conversations", icon: MessageSquare },
  { id: "contacts", label: "Contacts", icon: Users },
  { id: "tuition", label: "Tuition Requests", icon: ClipboardList },
  { id: "approvals", label: "Pending Approvals", icon: CheckCircle2 },
  { id: "schedules", label: "Approved Schedules", icon: CalendarCheck },
  { id: "memory", label: "Contact Memory", icon: Database },
  { id: "ai-settings", label: "AI Model Settings", icon: Bot },
  { id: "whatsapp-settings", label: "WhatsApp Settings", icon: Phone },
  { id: "monitoring", label: "Usage Monitoring", icon: Activity },
  { id: "security", label: "Security & Audit Logs", icon: ShieldAlert },
];

export default function App() {
  const { ownerId, isAuthenticated, checking, login, logout } = useAuth();
  const [activeTab, setActiveTab] = useState("overview");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying owner session...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginView onLogin={login} />;
  }

  const currentItem = NAV_ITEMS.find((item) => item.id === activeTab) || NAV_ITEMS[0];

  function handleNavigate(tabId) {
    setActiveTab(tabId);
    setMobileNavOpen(false);
  }

  function renderPage() {
    switch (activeTab) {
      case "overview":
        return <OverviewPage onNavigate={handleNavigate} />;
      case "conversations":
        return <ConversationsPage />;
      case "contacts":
        return <ContactsPage />;
      case "tuition":
        return <TuitionPage mode="all" />;
      case "approvals":
        return <TuitionPage mode="pending" />;
      case "schedules":
        return <SchedulesPage />;
      case "memory":
        return <MemoryPage />;
      case "ai-settings":
        return <AISettingsPage />;
      case "whatsapp-settings":
        return <WhatsAppSettingsPage />;
      case "monitoring":
        return <MonitoringPage />;
      case "security":
        return <SecurityAuditPage ownerId={ownerId} onLogout={logout} />;
      default:
        return <OverviewPage onNavigate={handleNavigate} />;
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <p className="text-sm font-semibold text-slate-900">Noman&apos;s AI Admin</p>
            <p className="text-xs text-slate-500">Owner: {ownerId}</p>
          </div>
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav aria-label="Dashboard sections" className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavigate(item.id)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                  active
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-3">
          <button
            type="button"
            onClick={logout}
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-700"
          >
            <LogOut className="h-4 w-4" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-5 py-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-lg font-semibold text-slate-900">{currentItem.label}</h1>
          </div>
          <span className="hidden rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 sm:inline-block">
            Owner Authenticated
          </span>
        </header>

        <main className="flex-1 p-5 sm:p-6">{renderPage()}</main>
      </div>
    </div>
  );
}

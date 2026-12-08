import { useEffect, useState } from "react";
import { adminApi } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

export function ConversationsPage() {
  const [search, setSearch] = useState("");
  const [contacts, setContacts] = useState([]);
  const [selectedContact, setSelectedContact] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadingContacts, setLoadingContacts] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoadingContacts(true);
    adminApi
      .getContacts(search)
      .then((rows) => {
        if (!active) return;
        setContacts(rows);
        if (rows.length > 0 && !selectedContact) {
          setSelectedContact(rows[0]);
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingContacts(false);
      });
    return () => {
      active = false;
    };
  }, [search]);

  useEffect(() => {
    if (!selectedContact) {
      setMessages([]);
      return;
    }
    let active = true;
    setLoadingMessages(true);
    adminApi
      .getContactMessages(selectedContact.id)
      .then((rows) => {
        if (active) setMessages(rows);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingMessages(false);
      });
    return () => {
      active = false;
    };
  }, [selectedContact]);

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search name or WhatsApp number..."
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
        />
        <div className="mt-3 max-h-[520px] space-y-1.5 overflow-y-auto">
          {loadingContacts ? <p className="text-xs text-slate-500">Loading contacts...</p> : null}
          {!loadingContacts && contacts.length === 0 ? (
            <p className="text-xs text-slate-500">No contacts found.</p>
          ) : null}
          {contacts.map((c) => {
            const active = selectedContact?.id === c.id;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedContact(c)}
                className={`w-full rounded-lg border px-3 py-2.5 text-left text-sm transition ${
                  active
                    ? "border-blue-500 bg-blue-50/70 text-blue-950"
                    : "border-transparent hover:bg-slate-50"
                }`}
              >
                <p className="font-medium">{c.name || "Unnamed Contact"}</p>
                <p className="text-xs text-slate-500">{c.whatsapp_number}</p>
              </button>
            );
          })}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
        {error ? <div className="mb-3 rounded-lg bg-rose-50 p-3 text-xs text-rose-700">{error}</div> : null}
        {!selectedContact ? (
          <p className="text-sm text-slate-500">Select a contact to view authorized conversation history.</p>
        ) : (
          <>
            <div className="border-b border-slate-100 pb-3">
              <h3 className="text-sm font-semibold text-slate-900">
                {selectedContact.name || "Unnamed Contact"} ({selectedContact.whatsapp_number})
              </h3>
              <p className="text-xs text-slate-500">
                Language: {selectedContact.language_preference || "auto"} · First greeting sent:{" "}
                {selectedContact.first_greeting_sent ? "Yes" : "No"}
              </p>
            </div>
            <div className="mt-4 max-h-[480px] space-y-3 overflow-y-auto pr-1">
              {loadingMessages ? <p className="text-xs text-slate-500">Loading messages...</p> : null}
              {!loadingMessages && messages.length === 0 ? (
                <p className="text-xs text-slate-500">No messages recorded for this contact yet.</p>
              ) : null}
              {messages.map((msg) => {
                const isAssistant = msg.sender === "assistant";
                return (
                  <div
                    key={msg.id}
                    className={`rounded-xl border p-3.5 text-sm ${
                      isAssistant
                        ? "ml-6 border-blue-100 bg-blue-50/60"
                        : "mr-6 border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                      <span className="font-semibold uppercase tracking-wide">
                        {isAssistant ? "Assistant" : "Contact"}
                      </span>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={msg.status} />
                        <span>{new Date(msg.timestamp).toLocaleString()}</span>
                      </div>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-slate-800">{msg.message_text}</p>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

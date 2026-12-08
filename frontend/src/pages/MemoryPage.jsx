import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../services/api";

export function MemoryPage() {
  const [contacts, setContacts] = useState([]);
  const [selectedContactId, setSelectedContactId] = useState("");
  const [memories, setMemories] = useState([]);
  const [newKey, setNewKey] = useState("");
  const [newValue, setNewValue] = useState("");
  const [editingValues, setEditingValues] = useState({});
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    adminApi
      .getContacts()
      .then((rows) => {
        setContacts(rows);
        if (rows.length > 0) {
          setSelectedContactId(String(rows[0].id));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  const loadMemories = useCallback(() => {
    if (!selectedContactId) {
      setMemories([]);
      return;
    }
    adminApi
      .getContactMemories(selectedContactId)
      .then((rows) => {
        setMemories(rows);
        const initialEdits = {};
        rows.forEach((m) => {
          initialEdits[m.id] = m.memory_value;
        });
        setEditingValues(initialEdits);
      })
      .catch((err) => setError(err.message));
  }, [selectedContactId]);

  useEffect(() => {
    loadMemories();
  }, [loadMemories]);

  async function handleAddMemory(event) {
    event.preventDefault();
    if (!selectedContactId) return;
    setError("");
    setFeedback("");
    try {
      await adminApi.upsertContactMemory(selectedContactId, newKey, newValue);
      setNewKey("");
      setNewValue("");
      setFeedback("Contact memory saved.");
      loadMemories();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleUpdateMemory(memoryId) {
    setError("");
    setFeedback("");
    try {
      await adminApi.updateContactMemory(selectedContactId, memoryId, editingValues[memoryId] || "");
      setFeedback("Contact memory updated.");
      loadMemories();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteMemory(memoryId) {
    setError("");
    setFeedback("");
    try {
      await adminApi.deleteContactMemory(selectedContactId, memoryId);
      setFeedback("Contact memory deleted.");
      loadMemories();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <label htmlFor="memory-contact-select" className="block text-xs font-semibold uppercase text-slate-500">
          Select Contact (Strictly Isolated Per Contact)
        </label>
        <select
          id="memory-contact-select"
          value={selectedContactId}
          onChange={(e) => setSelectedContactId(e.target.value)}
          className="mt-2 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
        >
          {contacts.length === 0 ? <option value="">No contacts yet</option> : null}
          {contacts.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name || "Unnamed"} ({c.whatsapp_number})
            </option>
          ))}
        </select>
      </div>

      {feedback ? <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{feedback}</div> : null}
      {error ? <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div> : null}

      {selectedContactId ? (
        <form onSubmit={handleAddMemory} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Add or Update Memory</h3>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              value={newKey}
              onChange={(e) => setNewKey(e.target.value)}
              placeholder="Key (e.g., learning_interest)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
            <input
              type="text"
              required
              value={newValue}
              onChange={(e) => setNewValue(e.target.value)}
              placeholder="Value (no passwords/OTP/cards)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
            >
              Save Memory
            </button>
          </div>
        </form>
      ) : null}

      <div className="space-y-2.5">
        {memories.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            No saved memories for this contact.
          </div>
        ) : (
          memories.map((mem) => (
            <div key={mem.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <span className="font-mono text-xs font-semibold text-blue-700">{mem.memory_key}</span>
                  <p className="text-xs text-slate-400">
                    Updated: {new Date(mem.updated_at).toLocaleString()}
                  </p>
                </div>
                <div className="flex flex-1 gap-2 sm:max-w-lg">
                  <input
                    type="text"
                    aria-label={`Value for ${mem.memory_key}`}
                    value={editingValues[mem.id] ?? ""}
                    onChange={(e) =>
                      setEditingValues((prev) => ({ ...prev, [mem.id]: e.target.value }))
                    }
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => handleUpdateMemory(mem.id)}
                    className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteMemory(mem.id)}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                  >
                    Delete
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

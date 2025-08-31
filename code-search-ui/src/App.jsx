import { useState } from "react";

export default function App() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSearch(e) {
    e.preventDefault();
    if (!query.trim()) return;

    setLoading(true);
    setError("");
    setResults([]);

    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setResults(data);
    } catch (err) {
      console.error(err);
      setError("Search failed. Check logs.");
    } finally {
      setLoading(false);
    }
  }

  async function handleReindex() {
    setLoading(true);
    try {
      await fetch(`/api/index`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reset: true }),
      });
      alert("Reindex started!");
    } catch (err) {
      alert("Reindex failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col items-center bg-gray-900 text-white p-6">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-bold mb-4">🔎 Code Search</h1>

        {/* Search + Reindex controls */}
        <form onSubmit={handleSearch} className="flex gap-2 mb-6">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search your codebase..."
            className="flex-1 p-2 rounded bg-gray-800 border border-gray-600 focus:outline-none focus:ring"
          />
          <button
            type="submit"
            className="px-4 py-2 bg-blue-600 rounded hover:bg-blue-700"
          >
            Search
          </button>
          <button
            type="button"
            onClick={handleReindex}
            className="px-4 py-2 bg-purple-600 rounded hover:bg-purple-700"
          >
            Reindex
          </button>
        </form>

        {loading && <p>⏳ Loading...</p>}
        {error && <p className="text-red-400">{error}</p>}

        {/* Results like ChatGPT */}
        <div className="space-y-6">
          {results.map((r, i) => (
            <div
              key={i}
              className="p-4 rounded-xl bg-[#1e1e1e] border border-gray-700 shadow-md"
            >
              <div className="flex justify-between items-center mb-2">
                <div>
                  <h2 className="font-semibold text-lg">{r.filename}</h2>
                  <p className="text-sm text-gray-400">{r.path}</p>
                </div>
                <span className="px-2 py-1 text-xs rounded bg-gray-700">
                  {r.lang}
                </span>
              </div>

              {/* ChatGPT-style code block */}
              <pre className="mt-2 bg-black p-4 rounded-md text-sm font-mono leading-relaxed overflow-x-auto whitespace-pre-wrap">
{`// ${r.filename}
${r.snippet}`}
              </pre>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

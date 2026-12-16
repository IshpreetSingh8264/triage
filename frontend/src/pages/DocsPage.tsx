import { useEffect, useRef, useState } from "react";
import { ClipboardPaste, FileText, Network, Sparkles, Trash2, Upload } from "lucide-react";
import { api } from "../lib/api";
import type { Doc } from "../lib/types";
import { Card, notify } from "../components/ui";
import { shortDate } from "../lib/format";

export function DocsPage() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [kind, setKind] = useState("runbook");
  const [busy, setBusy] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteName, setPasteName] = useState("pasted-diagram.txt");
  const [pasteText, setPasteText] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  async function load() {
    setDocs(await api.docs());
  }

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  async function seed() {
    setBusy(true);
    try {
      const result = await api.seedDemo();
      notify(`${result.created.length} demo docs added`, "success");
      await load();
    } catch (error) {
      notify(String(error), "error");
    } finally {
      setBusy(false);
    }
  }

  async function upload(file: File) {
    setBusy(true);
    try {
      const doc = await api.uploadDoc(file, kind);
      notify(`Parsed ${doc.name} (${doc.text?.length ?? 0} chars)`, "success");
      await load();
    } catch (error) {
      notify(String(error), "error");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!window.confirm("Delete this document?")) return;
    await api.deleteDoc(id);
    await load();
  }

  async function savePastedText() {
    if (!pasteText.trim()) return;
    setBusy(true);
    try {
      await api.createTextDoc(pasteName, pasteText, kind);
      notify("Pasted text saved as a document", "success");
      setPasteText("");
      setPasteOpen(false);
      await load();
    } catch (error) {
      notify(String(error), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="mr-auto">
            <h2 className="text-sm font-semibold text-slate-200">Architecture diagrams & runbooks</h2>
            <p className="text-[11px] text-slate-500">PDFs, text files and images are parsed (OCR for images). Topology edges are extracted from diagram text.</p>
          </div>
          <select className="input w-32" value={kind} onChange={(event) => setKind(event.target.value)}>
            <option value="runbook">runbook</option>
            <option value="diagram">diagram</option>
            <option value="postmortem">postmortem</option>
          </select>
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) upload(file);
              event.target.value = "";
            }}
          />
          <button className="btn-ghost" onClick={() => fileRef.current?.click()} disabled={busy}>
            <Upload size={13} /> Upload
          </button>
          <button className="btn-ghost" onClick={() => setPasteOpen((value) => !value)}>
            <ClipboardPaste size={13} /> Paste text
          </button>
          <button className="btn-primary" onClick={seed} disabled={busy}>
            <Sparkles size={13} /> Seed demo docs
          </button>
        </div>

        {pasteOpen && (
          <div className="mt-3 rounded-lg border border-white/10 bg-black/20 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <input className="input w-64" value={pasteName} onChange={(event) => setPasteName(event.target.value)} placeholder="document name" />
              <span className="text-[11px] text-slate-500">Use this when OCR or the file format can't give us text (e.g. an image diagram).</span>
              <button className="btn-primary ml-auto px-2.5 py-1 text-[11px]" onClick={savePastedText} disabled={busy || !pasteText.trim()}>
                Save
              </button>
            </div>
            <textarea
              className="input mt-2 h-28 resize-y font-mono text-[11px]"
              placeholder={"web -> gateway\ngateway -> orders\ngateway -> inventory\norders -> payments"}
              value={pasteText}
              onChange={(event) => setPasteText(event.target.value)}
            />
          </div>
        )}
      </Card>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {docs.map((doc) => {
          let topology: { nodes?: string[]; edges?: string[][] } = {};
          try {
            topology = JSON.parse(doc.topology_json || "{}");
          } catch {
            topology = {};
          }
          return (
            <Card key={doc.id} className="flex flex-col p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <FileText size={15} className="shrink-0 text-sky-300" />
                  <span className="truncate text-xs font-medium text-slate-200">{doc.name}</span>
                </div>
                <button className="text-slate-500 hover:text-rose-300" onClick={() => remove(doc.id)}>
                  <Trash2 size={13} />
                </button>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                <span className="chip">{doc.kind}</span>
                <span className="chip">{doc.text.length} chars</span>
                <span className="chip">{shortDate(doc.created_at)}</span>
              </div>
              {(topology.edges?.length ?? 0) > 0 && (
                <div className="mt-2 rounded-lg border border-white/5 bg-black/20 p-2">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-500">
                    <Network size={10} /> parsed topology
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {topology.edges!.map(([source, target], index) => (
                      <span key={index} className="font-mono text-[10px] text-slate-400">
                        {source}→{target}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <p className="mt-2 line-clamp-3 flex-1 text-[11px] leading-relaxed text-slate-500">{doc.text || "No extracted text."}</p>
              {!doc.text && (
                <div className="mt-2 rounded-md border border-amber-400/20 bg-amber-500/[0.06] p-2 text-[10px] leading-relaxed text-amber-200/80">
                  No text could be extracted from this file. Use <b>Paste text</b> to add its content manually.
                </div>
              )}
            </Card>
          );
        })}
      </div>
      {docs.length === 0 && <div className="card p-10 text-center text-xs text-slate-500">No docs yet. Seed the demo docs or upload a PDF.</div>}
    </div>
  );
}

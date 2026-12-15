"use client";

import { useState, type ChangeEvent, type DragEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, Loader2, Trash2, UploadCloud, XCircle } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import type { DocumentOut } from "@/types/api";

export default function UploadPage() {
  const queryClient = useQueryClient();
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: documents = [], isLoading } = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await api.get<DocumentOut[]>("/documents")).data,
    refetchInterval: (query) => {
      const list = query.state.data;
      return list?.some((d) => d.status === "processing") ? 3000 : false;
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return (await api.post<DocumentOut>("/documents/upload", formData)).data;
    },
    onSuccess: () => {
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (err) => setError(getApiError(err, "Upload failed.")),
  });

  const deleteMutation = useMutation({
    mutationFn: async (docId: number) => {
      await api.delete(`/documents/${docId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["weaknesses"] });
    },
  });

  const handleFile = (file?: File) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF files are supported.");
      return;
    }
    uploadMutation.mutate(file);
  };

  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragActive(false);
    handleFile(e.dataTransfer.files?.[0]);
  };

  const onFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    handleFile(e.target.files?.[0]);
    e.target.value = "";
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Upload Course Materials</h1>
        <p className="text-sm text-slate-600">
          PDFs are parsed page-by-page, clustered into syllabus topics, and indexed with pgvector HNSW.
        </p>
      </div>

      {/* Drag & Drop Zone */}
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={onDrop}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition ${
          dragActive
            ? "border-indigo-500 bg-indigo-50"
            : "border-slate-300 bg-white hover:border-indigo-400"
        }`}
      >
        <input type="file" accept=".pdf" onChange={onFileChange} className="hidden" />
        {uploadMutation.isPending ? (
          <Loader2 className="h-10 w-10 animate-spin text-indigo-600" />
        ) : (
          <UploadCloud className="h-10 w-10 text-indigo-600" />
        )}
        <p className="mt-3 text-sm font-semibold text-slate-900">
          {uploadMutation.isPending
            ? "Uploading PDF..."
            : "Drag & drop your course PDF here, or click to browse"}
        </p>
        <p className="mt-1 text-xs text-slate-500">Text-based PDFs up to 25 MB</p>
      </label>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Document List */}
      <div className="rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Your Library ({documents.length})</h2>
        </div>
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading documents...</div>
        ) : documents.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            No PDFs uploaded yet. Upload your first lecture notes above.
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {documents.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
                <div className="flex items-start gap-3">
                  <FileText className="mt-0.5 h-5 w-5 text-indigo-600" />
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{doc.title}</p>
                    <p className="text-xs text-slate-500">
                      {doc.filename} · {doc.page_count} pages · {doc.chunk_count} chunks
                    </p>
                    {doc.error_message && (
                      <p className="mt-1 text-xs text-red-600">{doc.error_message}</p>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  {doc.status === "ready" && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Ready
                    </span>
                  )}
                  {doc.status === "processing" && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" /> Indexing...
                    </span>
                  )}
                  {doc.status === "failed" && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">
                      <XCircle className="h-3.5 w-3.5" /> Failed
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(doc.id)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="Delete document"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

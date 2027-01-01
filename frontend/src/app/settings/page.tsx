"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Save, Shield } from "lucide-react";
import { API_BASE, api } from "@/lib/api";
import type { PublicSettings } from "@/lib/types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorBanner,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

export default function SettingsPage() {
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [llmProvider, setLlmProvider] = useState<"groq" | "gemini" | "heuristic">("groq");
  const [groqModel, setGroqModel] = useState("openai/gpt-oss-120b");
  const [geminiModel, setGeminiModel] = useState("gemini-2.5-flash");
  const [groqApiKey, setGroqApiKey] = useState("");
  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [maxArticles, setMaxArticles] = useState(60);
  const [logLevel, setLogLevel] = useState("INFO");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.settings();
      setSettings(res);
      setLlmProvider(res.llm_provider);
      setGroqModel(res.groq_model);
      setGeminiModel(res.gemini_model);
      setMaxArticles(res.news_max_articles_per_date);
      setLogLevel(res.log_level);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async () => {
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        llm_provider: llmProvider,
        groq_model: groqModel,
        gemini_model: geminiModel,
        news_max_articles_per_date: maxArticles,
        log_level: logLevel,
      };
      if (groqApiKey.trim()) body.groq_api_key = groqApiKey.trim();
      if (geminiApiKey.trim()) body.gemini_api_key = geminiApiKey.trim();
      const updated = await api.updateSettings(body);
      setSettings(updated);
      setGroqApiKey("");
      setGeminiApiKey("");
      setSavedMsg("Settings saved securely on backend (.env). API keys are never exposed to the browser.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Settings"
        description="Manage LLM providers, Groq primary inference, models, news discovery, and logging. Secrets remain strictly server-side."
        actions={
          settings && (
            <Badge tone="violet" className="font-mono uppercase">
              Active: {settings.llm_provider} • {settings.active_model}
            </Badge>
          )
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {savedMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-[#10b981]/30 bg-[#10b981]/10 px-4 py-3 text-xs text-[#6ee7b7]">
          <CheckCircle2 className="h-4 w-4" />
          {savedMsg}
        </div>
      )}

      {loading ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>LLM Provider & Model Selection</CardTitle>
              <Badge tone="blue">Groq Primary</Badge>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div>
                <label className="mb-1 block text-[#8b9bb4]">Active Provider</label>
                <select
                  value={llmProvider}
                  onChange={(e) => setLlmProvider(e.target.value as "groq" | "gemini" | "heuristic")}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 text-xs text-[#e6edf7] outline-none"
                >
                  <option value="groq">Groq (Primary Fast Inference)</option>
                  <option value="gemini">Google Gemini</option>
                  <option value="heuristic">Heuristic (Deterministic Offline)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 flex items-center justify-between text-[#8b9bb4]">
                  <span>Groq Model</span>
                  <Badge tone={settings?.groq_configured ? "emerald" : "amber"}>
                    {settings?.groq_configured ? "Key Configured" : "Missing Key"}
                  </Badge>
                </label>
                <select
                  value={groqModel}
                  onChange={(e) => setGroqModel(e.target.value)}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 font-mono text-xs text-[#e6edf7] outline-none"
                >
                  {(settings?.available_groq_models || [groqModel]).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 flex items-center justify-between text-[#8b9bb4]">
                  <span>Gemini Model</span>
                  <Badge tone={settings?.gemini_configured ? "emerald" : "neutral"}>
                    {settings?.gemini_configured ? "Key Configured" : "Optional"}
                  </Badge>
                </label>
                <select
                  value={geminiModel}
                  onChange={(e) => setGeminiModel(e.target.value)}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 font-mono text-xs text-[#e6edf7] outline-none"
                >
                  {(settings?.available_gemini_models || [geminiModel]).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-[#a78bfa]" />
                <CardTitle>Secure API Key Management</CardTitle>
              </div>
              <Badge tone="emerald">
                <Shield className="h-3 w-3" />
                Server-side only
              </Badge>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div>
                <label className="mb-1 block text-[#8b9bb4]">
                  Update Groq API Key (leave blank to keep existing)
                </label>
                <input
                  type="password"
                  value={groqApiKey}
                  onChange={(e) => setGroqApiKey(e.target.value)}
                  placeholder={settings?.groq_configured ? "•••••••••••••••• (configured on backend)" : "gsk_..."}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 font-mono text-xs text-[#e6edf7] outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-[#8b9bb4]">
                  Update Gemini API Key (leave blank to keep existing)
                </label>
                <input
                  type="password"
                  value={geminiApiKey}
                  onChange={(e) => setGeminiApiKey(e.target.value)}
                  placeholder={settings?.gemini_configured ? "•••••••••••••••• (configured on backend)" : "AIza..."}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 font-mono text-xs text-[#e6edf7] outline-none"
                />
              </div>

              <p className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 text-[11px] text-[#8b9bb4]">
                API keys are written directly to the gitignored backend <code className="font-mono text-[#cbd5e1]">.env</code> file and are never returned in API responses or stored in browser storage.
              </p>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Backend, News Pipeline & Logging</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-4 text-xs md:grid-cols-4">
              <div>
                <label className="mb-1 block text-[#8b9bb4]">Backend URL</label>
                <input
                  type="text"
                  readOnly
                  value={API_BASE}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#0b101b] px-3 font-mono text-xs text-[#94a3b8] outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[#8b9bb4]">News Discovery Provider</label>
                <input
                  type="text"
                  readOnly
                  value={settings?.news_provider || "GDELT + RSS"}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#0b101b] px-3 text-xs text-[#94a3b8] outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[#8b9bb4]">Max Articles / Date</label>
                <input
                  type="number"
                  min={10}
                  max={150}
                  value={maxArticles}
                  onChange={(e) => setMaxArticles(Number(e.target.value))}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 font-mono text-xs text-[#e6edf7] outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[#8b9bb4]">Log Level</label>
                <select
                  value={logLevel}
                  onChange={(e) => setLogLevel(e.target.value)}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-3 text-xs text-[#e6edf7] outline-none"
                >
                  <option value="DEBUG">DEBUG</option>
                  <option value="INFO">INFO</option>
                  <option value="WARNING">WARNING</option>
                  <option value="ERROR">ERROR</option>
                </select>
              </div>
            </CardContent>
          </Card>

          <div className="lg:col-span-2 flex justify-end">
            <Button onClick={handleSave} disabled={saving}>
              <Save className="h-4 w-4" />
              {saving ? "Saving..." : "Save Configuration"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

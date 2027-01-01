"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ExternalLink, Newspaper } from "lucide-react";
import { api } from "@/lib/api";
import type { NewsResponse } from "@/lib/types";
import { topicLabel } from "@/lib/utils";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

export default function NewsSourcesPage() {
  const [data, setData] = useState<NewsResponse | null>(null);
  const [topic, setTopic] = useState("all");
  const [newsDate, setNewsDate] = useState("all");
  const [sourceMode, setSourceMode] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.news({ topic, news_date: newsDate, source_mode: sourceMode });
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load news sources");
    } finally {
      setLoading(false);
    }
  }, [topic, newsDate, sourceMode]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="News Sources"
        description="Inspect collected articles, topic classification, extraction status, and provenance. Offline fixtures are always explicitly labeled."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={sourceMode}
              onChange={(e) => setSourceMode(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Sources</option>
              <option value="live">Live Cache (GDELT/RSS)</option>
              <option value="fixture">Offline Fixture Only</option>
            </select>
            <select
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Topics</option>
              <option value="sports">Sports</option>
              <option value="entertainment">Entertainment</option>
              <option value="politics">Politics</option>
              <option value="business">Business</option>
              <option value="technology">Technology</option>
              <option value="other">Other</option>
            </select>
            <select
              value={newsDate}
              onChange={(e) => setNewsDate(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Dates</option>
              {data?.available_dates.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Total Shown</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#f1f5f9]">{data?.total ?? 0}</div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Live Cached Articles</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#34d399]">
            {data?.live_cached_count ?? 0}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">GDELT Doc API & RSS</div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Offline Fixture Articles</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#fbbf24]">
            {data?.offline_fixture_count ?? 0}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">Clearly labeled test fixtures</div>
        </Card>
      </div>

      {loading ? (
        <Skeleton className="h-80" />
      ) : !data?.articles.length ? (
        <EmptyState
          title="No articles matching filter"
          description="Fetch live historical news by running a workflow with Live GDELT / RSS in Agent Workspace, or switch filter to All Sources."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1e293b] bg-[#0b101b] text-[10px] uppercase tracking-wider text-[#64748b]">
                <tr>
                  <th className="px-4 py-3">Origin / Provider</th>
                  <th className="px-4 py-3">Headline</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Topic</th>
                  <th className="px-4 py-3">Extraction</th>
                  <th className="px-4 py-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e293b]">
                {data.articles.slice(0, 100).map((art) => (
                  <tr key={`${art.data_origin}-${art.article_id}`} className="hover:bg-[#131c2e]/60 transition-colors">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Badge tone={art.data_origin === "live_cache" ? "emerald" : "amber"}>
                        <Newspaper className="h-3 w-3" />
                        {art.data_origin === "live_cache" ? "Live" : "Fixture"}
                      </Badge>
                    </td>
                    <td className="max-w-md px-4 py-3">
                      <div className="font-medium text-[#e6edf7]">{art.title}</div>
                      {art.source_name && (
                        <div className="mt-0.5 text-[10px] text-[#64748b]">{art.source_name}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[#94a3b8] whitespace-nowrap">
                      {art.published_date}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Badge tone="cyan">{topicLabel(art.detailed_topic)}</Badge>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="text-[11px] text-[#cbd5e1]">{art.extraction_method}</div>
                      <div className="text-[10px] text-[#64748b]">
                        {art.full_text?.length > 80 ? "Full text available" : "Headline only"}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[#60a5fa] hover:underline"
                      >
                        Open <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

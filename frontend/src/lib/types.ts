export type AgentStatus = "idle" | "queued" | "running" | "completed" | "failed";

export interface AgentInfo {
  id: string;
  name: string;
  short_name: string;
  description: string;
  group: "news" | "creator" | "player" | "learning";
  icon: string;
  status: AgentStatus;
  progress: number;
  current_task: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  model_used: string | null;
  token_usage: Record<string, number> | null;
  input_summary: Record<string, unknown> | null;
  output_summary: Record<string, unknown> | null;
  errors: string[];
  warnings: string[];
  executions_count: number;
  logs?: AgentLogEntry[];
}

export interface AgentLogEntry {
  timestamp: string;
  level: string;
  message: string;
  meta?: Record<string, unknown>;
}

export interface WorkflowState {
  workflow_id: string | null;
  mode: "train" | "evaluate" | "single" | null;
  status: "idle" | "running" | "completed" | "stopped" | "failed";
  started_at: string | null;
  completed_at: string | null;
  current_stage: string | null;
  current_round: number;
  total_rounds: number;
  message: string;
  error: string | null;
  source_mode: "live" | "fixture";
  active_provider: string;
  active_model: string;
}

export interface CreatorConfig {
  version: number;
  overall_difficulty: number;
  clue_complexity: number;
  answer_familiarity: number;
  news_relevance_threshold: number;
  topic_weights: Record<string, number>;
  preferred_word_length_min: number;
  preferred_word_length_max: number;
  clue_hint_directness: number;
  cross_persona_balance_weight: number;
  max_words_per_topic: number;
  learning_rate: number;
}

export interface TimelineItem {
  id: string;
  agent_id: string;
  agent_name: string;
  status: AgentStatus;
  progress: number;
  details: string;
  start_time: string;
  duration_ms: number | null;
}

export interface DashboardData {
  kpis: {
    total_training_rounds: number;
    puzzles_generated: number;
    avg_words_solved: number;
    avg_success_rate_pct: number;
    current_config_version: number;
    llm_provider: string;
    active_model: string;
    total_agent_executions: number;
  };
  workflow: WorkflowState;
  current_config: CreatorConfig;
  timeline: TimelineItem[];
  recent_events: BackendEvent[];
}

export interface BackendEvent {
  id: number;
  type: string;
  timestamp: string;
  data: Record<string, unknown>;
}

export interface PuzzleSummary {
  puzzle_id: string;
  news_date: string;
  kind: "evaluation" | "training" | "studio";
  word_count: number;
  persona_scores: Record<string, number>;
  mean_words_solved: number;
  valid: boolean;
  file_path: string;
  source_domains: string[];
}

export interface PuzzleWord {
  id: string;
  direction: "across" | "down";
  row: number;
  col: number;
  answer?: string;
  length?: number;
  clue: string;
  topic: string;
  source?: {
    title: string;
    url: string;
    published_date: string;
  };
}

export interface PuzzleData {
  puzzle_id: string;
  news_date: string;
  grid: string[];
  words: PuzzleWord[];
  plays: Array<{
    persona: string;
    attempts: Array<{ word: string; guess: string }>;
    gave_up: boolean;
    words_solved: number;
  }>;
}

export interface ValidationCheck {
  name: string;
  passed: boolean;
}

export interface PuzzleDetailResponse {
  puzzle: PuzzleData;
  validation: {
    passed: boolean;
    errors: string[];
    checks: ValidationCheck[];
  };
  report: Record<string, unknown> | null;
  solution_included: boolean;
}

export interface SimulationAttempt {
  word_id: string;
  guess: string;
  correct: boolean;
  consecutive_misses_after: number;
  topic: string;
  clue?: string;
  word_length: number;
}

export interface PersonaSimData {
  persona: string;
  miss_limit: number;
  words_solved: number;
  incorrect_attempts: number;
  total_attempts: number;
  max_consecutive_misses: number;
  final_consecutive_misses: number;
  gave_up: boolean;
  success_rate: number;
  attempts: SimulationAttempt[];
}

export interface SimulationDetail {
  simulation_id: string;
  puzzle_id: string;
  news_date: string;
  model_used?: string;
  source_mode?: string;
  status: string;
  personas: Record<string, PersonaSimData>;
}

export interface TrainingRoundSummary {
  round: number;
  puzzle_id: string;
  news_date: string;
  config_version_used: number;
  config_version_next: number;
  combined_loss: number;
  mean_words_solved: number;
  all_in_target_band: boolean;
  persona_scores: Record<string, number>;
  persona_gave_up: Record<string, boolean>;
  grid_quality_score: number;
  intersection_count: number;
  avg_clue_quality: number;
  parameters_changed: Record<string, { from: unknown; to: unknown }>;
  identified_problems: string[];
}

export interface TrainingRoundsResponse {
  summary: {
    rounds_completed: number;
    llm_provider: string;
    data_source: string;
    initial_loss: number | null;
    final_loss: number | null;
    loss_delta: number;
    rounds: TrainingRoundSummary[];
    final_config: CreatorConfig;
  } | null;
  rounds: Record<string, unknown>[];
  current_config: CreatorConfig;
  target_band: [number, number];
}

export interface OptimizationHistoryResponse {
  history: Array<{
    round_number: number;
    puzzle_id: string;
    news_date: string;
    persona_scores: Record<string, number>;
    identified_problems: string[];
    parameters_changed: Record<string, { from: unknown; to: unknown }>;
    objective_before: number;
    expected_objective_direction: string;
    notes: string;
  }>;
  current_config: CreatorConfig;
  config_versions: CreatorConfig[];
}

export interface AnalyticsResponse {
  by_round: Array<{
    label: string;
    round: number;
    news_date: string;
    avg_solved: number;
    loss: number;
    sports_fan: number;
    entertainment_fan: number;
    current_affairs_fan: number;
    grid_quality: number;
    avg_clue_quality: number;
  }>;
  evaluations: Array<Record<string, unknown>>;
  persona_performance: Array<{
    persona: string;
    key: string;
    avg_solved: number;
    correct: number;
    incorrect: number;
  }>;
  topic_performance: Array<{
    topic: string;
    key: string;
    correct: number;
    incorrect: number;
    accuracy_pct: number;
  }>;
  clue_difficulty_distribution: Array<{ bucket: string; count: number }>;
  validation_success_rate_pct: number;
  total_puzzles: number;
  initial_loss: number | null;
  final_loss: number | null;
  available_dates: string[];
}

export interface EvaluationOverviewResponse {
  summary: {
    llm_provider: string;
    data_source: string;
    frozen_config: CreatorConfig;
    evaluations: Array<{
      puzzle_id: string;
      news_date: string;
      output_path: string;
      frozen_config_version: number;
      combined_loss: number;
      mean_words_solved: number;
      all_in_target_band: boolean;
      persona_scores: Record<string, number>;
      persona_gave_up: Record<string, boolean>;
      grid_quality_score: number;
      intersection_count: number;
      avg_clue_quality: number;
      validation_status: string;
    }>;
  } | null;
  training_baseline: {
    initial_loss: number | null;
    final_loss: number | null;
  };
  evaluations: PuzzleSummary[];
  frozen_config: CreatorConfig;
}

export interface NewsArticleItem {
  article_id: string;
  title: string;
  url: string;
  published_date: string;
  summary: string;
  full_text: string;
  source_name: string;
  detailed_topic: string;
  canonical_topic: string;
  topic_confidence: number;
  extraction_method: string;
  data_origin: "live_cache" | "offline_fixture";
}

export interface NewsResponse {
  articles: NewsArticleItem[];
  total: number;
  live_cached_count: number;
  offline_fixture_count: number;
  available_dates: string[];
}

export interface PublicSettings {
  llm_provider: "groq" | "gemini" | "heuristic";
  active_model: string;
  groq_configured: boolean;
  groq_model: string;
  gemini_configured: boolean;
  gemini_model: string;
  available_groq_models: string[];
  available_gemini_models: string[];
  news_provider: string;
  news_max_articles_per_date: number;
  gdelt_base_url: string;
  log_level: string;
  training_dates: string[];
  evaluation_dates: string[];
  fixture_available: boolean;
}

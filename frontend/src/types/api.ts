export interface User {
  id: number;
  name: string;
  email: string;
  preferred_session_minutes: 25 | 30 | 45;
  default_daily_hours: number;
  explanation_style: "standard" | "simplified";
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface TopicOut {
  id: number;
  name: string;
  summary: string | null;
}

export interface DocumentOut {
  id: number;
  title: string;
  filename: string;
  page_count: number;
  chunk_count: number;
  status: "processing" | "ready" | "failed";
  error_message: string | null;
  created_at: string;
}

export interface Citation {
  chunk_id: number;
  page_number: number;
  snippet: string;
}

export interface ChatMessage {
  id: number;
  conversation_id?: number;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at?: string;
}

export interface ChatAskResponse {
  conversation_id: number;
  answer: string;
  citations: Citation[];
}

export interface QuestionOut {
  id: number;
  topic_id: number | null;
  topic_name: string;
  prompt: string;
  options: string[];
  source_page: number | null;
}

export interface QuizOut {
  id: number;
  document_id: number;
  title: string;
  created_at: string;
  questions: QuestionOut[];
}

export interface GradedQuestion {
  question_id: number;
  topic_id: number | null;
  topic_name: string;
  selected_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
  source_page: number | null;
}

export interface WeakTopicSummary {
  topic_id: number;
  topic_name: string;
  accuracy: number;
  total_attempts: number;
  is_weak: boolean;
}

export interface QuizAttemptResponse {
  attempt_id: number;
  quiz_id: number;
  score: number;
  correct_count: number;
  total_questions: number;
  graded_questions: GradedQuestion[];
  weak_topics: WeakTopicSummary[];
}

export interface TopicProgress {
  topic_id: number;
  topic_name: string;
  document_id: number;
  document_title: string;
  total_attempts: number;
  correct_attempts: number;
  accuracy: number;
  is_weak: boolean;
  status: "weak" | "strong" | "untested";
}

export interface WeaknessAnalyticsResponse {
  total_topics: number;
  weak_count: number;
  strong_count: number;
  untested_count: number;
  average_accuracy: number;
  exam_readiness: number;
  topics: TopicProgress[];
}

export interface SprintItem {
  id: number;
  topic_id: number;
  topic_name: string;
  accuracy: number | null;
  is_weak: boolean;
  day_number: number;
  scheduled_date: string;
  duration_minutes: number;
  priority: "high" | "medium" | "low";
  focus_chunk_ids: number[];
  focus_pages: number[];
  completed: boolean;
}

export interface SprintDay {
  day_number: number;
  scheduled_date: string;
  total_minutes: number;
  items: SprintItem[];
}

export interface SprintPlanResponse {
  plan_id: number;
  document_id: number;
  document_title: string;
  exam_date: string;
  daily_hours: number;
  days_remaining: number;
  days: SprintDay[];
}

export interface ToggleItemResponse {
  item_id: number;
  completed: boolean;
}

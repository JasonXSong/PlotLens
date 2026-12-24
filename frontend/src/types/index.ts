// 与后端 Pydantic schema 对齐的类型定义

export interface Book {
  id: string
  title: string
  author?: string
  cover?: string
  description?: string
  chapter_count: number
  created_at: string
  updated_at: string
}

export interface Chapter {
  id: string
  book_id: string
  idx: number
  chapter_no?: string
  title?: string
  word_count: number
  needs_fix: boolean
}

export interface ChapterSummary {
  chapter_id: string
  model: string
  summary_json: ChapterSummaryData
  created_at: string
}

export interface ChapterSummaryData {
  chapter_no: number
  title: string
  summary: string
  key_turning_points: string[]
  foreshadowing: string[]
  characters_involved: string[]
  next_hint: string
}

export interface Character {
  id: string
  book_id: string
  name: string
  aliases: string[]
  first_appearance_idx?: number
  description?: string
}

export interface ProfileData {
  personality_traits: string[]
  beliefs: string[]
  behavior_patterns: string[]
  goals: string[]
}

export interface EvidenceItem {
  chapter: number
  quote: string
  trait: string
}

export interface ChangeItem {
  dimension: string
  before: string
  after: string
  reason: string
  trigger_chapters: number[]
  change_type: 'transformation' | 'enrichment'
}

export interface CharacterAnalysis {
  character: string
  verdict: 'transformation' | 'enrichment'
  profile: ProfileData
  evidence: EvidenceItem[]
  changes: ChangeItem[]
  chapter_profiles?: ChapterProfileData[]
  summary: string
}

export interface ChapterProfileData {
  chapter: number
  personality_traits: string[]
  beliefs: string[]
  behavior_patterns: string[]
  goals: string[]
  evidence: Array<{ quote: string; trait: string }>
}

export interface Branch {
  id: string
  book_id: string
  anchor_type: 'chapter' | 'plot'
  anchor_chapter_id?: string
  anchor_plot_desc?: string
  parent_branch_id?: string
  premise?: string
  title?: string
  created_at: string
  contents: BranchContent[]
  children: Branch[]
}

export interface BranchContent {
  id: string
  branch_id?: string
  content: string
  word_count: number
  model: string
}

export interface BranchSettings {
  context_chapters: number
  constraint: 'reference' | 'strict'
  target_words: number
}

export type ModelProvider = 'deepseek' | 'ollama'

export interface ModelConfig {
  provider: ModelProvider
  api_key?: string
  base_url?: string
  model_name: string
  is_active: boolean
}

export interface Task {
  id: string
  type: string
  status: 'pending' | 'running' | 'done' | 'failed'
  progress: number
  error?: string
}

export interface UsageInfo {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export interface UsageSummary {
  total: UsageInfo
  count: number
  by_kind: Array<UsageInfo & { kind: string }>
}

export interface RangeSummaryData {
  start_idx: number
  end_idx: number
  summary: string
  key_turning_points: string[]
  foreshadowing: string[]
  characters_involved: string[]
  next_hint: string
}

export interface CharacterAnalysisHistoryItem {
  id: string
  character_id: string
  range_a_start: number
  range_a_end: number
  verdict: 'transformation' | 'enrichment'
  analysis: CharacterAnalysis
  model: string
  created_at: string
}

export interface CachedSummaries {
  chapter_summaries: Array<{
    chapter_id: string
    chapter_idx: number
    model: string
    summary: ChapterSummaryData
    created_at: string
  }>
  range_summaries: Array<{
    id: string
    start_idx: number
    end_idx: number
    model: string
    summary: RangeSummaryData
    created_at: string
  }>
}

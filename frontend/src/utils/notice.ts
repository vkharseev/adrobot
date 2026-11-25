export type NoticeKind = 'error' | 'success' | 'warning' | 'info'

export interface Notice {
  kind: NoticeKind
  title: string
  details?: string[]
}

import type { EditorStatus, PublishStatus, SyncStatus } from '../api/types'

export type BadgeTone = 'success' | 'warning' | 'danger' | 'muted' | 'info'

export const publishStatusLabels: Record<PublishStatus, string> = {
  draft: 'Черновик',
  publishing: 'Публикация...',
  published: 'Опубликована',
  publication_failed: 'Ошибка публикации',
  publication_unknown: 'Результат неизвестен',
}

export function publishStatusTone(status: PublishStatus): BadgeTone {
  switch (status) {
    case 'published':
      return 'success'
    case 'publication_failed':
      return 'danger'
    case 'publication_unknown':
      return 'warning'
    case 'publishing':
      return 'info'
    default:
      return 'muted'
  }
}

export const syncStatusLabels: Record<SyncStatus, string> = {
  pending_create: 'Ожидает создания',
  synced: 'Синхронизировано',
  pending_update: 'Ожидает изменения',
  pending_delete: 'Ожидает удаления',
  removed: 'Удалён',
  failed: 'Ошибка',
  unknown: 'Результат неизвестен',
}

export function syncStatusTone(status: SyncStatus): BadgeTone {
  switch (status) {
    case 'synced':
      return 'success'
    case 'pending_create':
    case 'pending_update':
    case 'pending_delete':
      return 'warning'
    case 'removed':
      return 'muted'
    case 'failed':
    case 'unknown':
      return 'danger'
    default:
      return 'muted'
  }
}

export const editorStatusLabels: Record<EditorStatus, string> = {
  synced: 'Синхронизировано',
  pending: 'Есть неопубликованные изменения',
  failed: 'Ошибка синхронизации',
  unknown: 'Результат неизвестен',
}

export function editorStatusTone(status: EditorStatus): BadgeTone {
  switch (status) {
    case 'synced':
      return 'success'
    case 'pending':
      return 'warning'
    case 'failed':
    case 'unknown':
      return 'danger'
    default:
      return 'muted'
  }
}

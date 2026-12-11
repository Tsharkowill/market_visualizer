/**
 * CreateTagDialog — assign an existing tag or create a new tag and assign it to an asset.
 */
import { useEffect, useState } from 'react'
import type { Tag } from '../../api/client'

export interface TagDialogState {
  open: boolean
  assetId: string | null
}

interface CreateTagDialogProps {
  open: boolean
  onClose: () => void
  assetId: string | null
  existingTags?: Tag[]
  onCreate: (name: string, assetId: string) => Promise<void>
  onAssignExisting?: (tagId: string, assetId: string) => Promise<void>
}

export function CreateTagDialog({
  open,
  onClose,
  assetId,
  existingTags = [],
  onCreate,
  onAssignExisting,
}: CreateTagDialogProps) {
  const [name, setName] = useState('')
  const [selectedTagId, setSelectedTagId] = useState<string>('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (open) {
      setName('')
      setSelectedTagId('')
      setError(null)
      setCreating(false)
    }
  }, [open, assetId])

  if (!open) return null

  const handleAssignExisting = async () => {
    if (!assetId || !selectedTagId || !onAssignExisting) return
    setCreating(true)
    setError(null)
    try {
      await onAssignExisting(selectedTagId, assetId)
      setSelectedTagId('')
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to assign tag')
    } finally {
      setCreating(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!assetId || !name.trim()) return
    setCreating(true)
    setError(null)
    try {
      await onCreate(name.trim(), assetId)
      setName('')
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create tag')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div
      data-testid="create-tag-dialog"
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        background: 'rgba(0,0,0,0.4)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
      }}
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: '#fff',
          borderRadius: 12,
          padding: 24,
          width: 360,
          boxShadow: '0 20px 60px rgba(0,0,0,0.2)',
        }}
      >
        <h3 style={{ margin: '0 0 16px', fontSize: 16 }}>Create & Assign Tag</h3>
        {existingTags.length > 0 && onAssignExisting && (
          <div style={{ marginBottom: 16, paddingBottom: 12, borderBottom: '1px solid #e2e8f0' }}>
            <label style={{ display: 'block', fontSize: 13, color: '#475569', marginBottom: 4 }}>
              Apply Existing Tag
            </label>
            <div style={{ display: 'flex', gap: 8 }}>
              <select
                data-testid="existing-tag-select"
                value={selectedTagId}
                onChange={(e) => setSelectedTagId(e.target.value)}
                style={{
                  flex: 1,
                  padding: '8px 10px',
                  borderRadius: 6,
                  border: '1px solid #cbd5e1',
                  fontSize: 13,
                }}
              >
                <option value="">Select existing tag...</option>
                {existingTags.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
              <button
                data-testid="btn-assign-existing-tag"
                type="button"
                disabled={!selectedTagId || creating}
                onClick={handleAssignExisting}
                style={{
                  padding: '8px 12px',
                  borderRadius: 6,
                  border: 'none',
                  background: selectedTagId ? '#10b981' : '#cbd5e1',
                  color: '#fff',
                  fontSize: 13,
                  cursor: selectedTagId ? 'pointer' : 'not-allowed',
                }}
              >
                Apply
              </button>
            </div>
          </div>
        )}
        <form onSubmit={handleSubmit}>
          <div style={{ marginBottom: 12 }}>
            <label style={{ display: 'block', fontSize: 13, color: '#475569', marginBottom: 4 }}>
              Tag Name
            </label>
            <input
              data-testid="tag-name-input"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Dividend Aristocrat"
              autoFocus
              style={{
                width: '100%',
                padding: '8px 12px',
                borderRadius: 6,
                border: '1px solid #cbd5e1',
                fontSize: 14,
                boxSizing: 'border-box',
              }}
            />
          </div>
          {error && (
            <div data-testid="tag-error" style={{ color: '#ef4444', fontSize: 13, marginBottom: 8 }}>
              {error}
            </div>
          )}
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: '8px 16px',
                borderRadius: 6,
                border: '1px solid #cbd5e1',
                background: '#fff',
                color: '#475569',
                fontSize: 13,
                cursor: 'pointer',
              }}
            >
              Cancel
            </button>
            <button
              data-testid="btn-create-tag"
              type="submit"
              disabled={!name.trim() || creating}
              style={{
                padding: '8px 16px',
                borderRadius: 6,
                border: 'none',
                background: name.trim() ? '#3b82f6' : '#cbd5e1',
                color: '#fff',
                fontSize: 13,
                cursor: name.trim() ? 'pointer' : 'not-allowed',
              }}
            >
              {creating ? 'Creating...' : 'Create & Assign'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

/**
 * AddToCollectionDialog — choose an existing collection or create a new one.
 */
import { useEffect, useState } from 'react'
import type { Collection } from '../../api/client'

export interface CollectionDialogState {
  open: boolean
  assetIds: string[]
}

interface AddToCollectionDialogProps {
  open: boolean
  assetIds: string[]
  onClose: () => void
  collections: Collection[]
  onAddToCollection: (assetIds: string[], collectionId: string) => Promise<void>
  onCreateAndAdd: (name: string, assetIds: string[]) => Promise<void>
}

export function AddToCollectionDialog({
  open,
  assetIds,
  onClose,
  collections,
  onAddToCollection,
  onCreateAndAdd,
}: AddToCollectionDialogProps) {
  const [selectedCollection, setSelectedCollection] = useState<string | null>(null)
  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (open) {
      setSelectedCollection(null)
      setNewName('')
      setError(null)
      setCreating(false)
    }
  }, [open])

  if (!open) return null

  const handleAddExisting = async () => {
    if (!selectedCollection || assetIds.length === 0) return
    setCreating(true)
    setError(null)
    try {
      await onAddToCollection(assetIds, selectedCollection)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add to collection')
    } finally {
      setCreating(false)
    }
  }

  const handleCreateNew = async () => {
    if (!newName.trim() || assetIds.length === 0) return
    setCreating(true)
    setError(null)
    try {
      await onCreateAndAdd(newName.trim(), assetIds)
      setNewName('')
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create collection')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div data-testid="add-to-collection-dialog" style={{
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      background: 'rgba(0,0,0,0.4)', display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1000,
    }} onClick={onClose}>
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: '#fff', borderRadius: 12, padding: 24, width: 400,
          boxShadow: '0 20px 60px rgba(0,0,0,0.2)',
        }}
      >
        <h3 style={{ margin: '0 0 16px', fontSize: 16 }}>
          Add {assetIds.length} asset{assetIds.length > 1 ? 's' : ''} to Collection
        </h3>

        {error && (
          <div data-testid="collection-error" style={{ color: '#ef4444', fontSize: 13, marginBottom: 12 }}>
            {error}
          </div>
        )}

        {/* Existing collections */}
        <div style={{ marginBottom: 16 }}>
          <label style={{ display: 'block', fontSize: 13, color: '#475569', marginBottom: 6 }}>
            Existing Collections
          </label>
          {collections.length === 0 ? (
            <div style={{ fontSize: 13, color: '#94a3b8', padding: 8 }}>No collections yet</div>
          ) : (
            <div style={{ maxHeight: 150, overflowY: 'auto', border: '1px solid #e2e8f0', borderRadius: 6 }}>
              {collections.map((coll) => (
                <button
                  key={coll.id}
                  data-testid={`collection-option-${coll.id}`}
                  onClick={() => setSelectedCollection(selectedCollection === coll.id ? null : coll.id)}
                  style={{
                    display: 'block', width: '100%', padding: '8px 12px', textAlign: 'left',
                    background: selectedCollection === coll.id ? '#e0f2fe' : '#fff',
                    border: 'none', borderBottom: '1px solid #f1f5f9',
                    color: '#334155', fontSize: 13, cursor: 'pointer',
                  }}
                >
                  {coll.name}
                </button>
              ))}
            </div>
          )}
        </div>

        <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: 12, marginTop: 12 }}>
          <label style={{ display: 'block', fontSize: 13, color: '#475569', marginBottom: 6 }}>
            Or create a new collection
          </label>
          <input
            data-testid="new-collection-name-input"
            type="text"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Collection name"
            style={{
              width: '100%', padding: '8px 12px', borderRadius: 6,
              border: '1px solid #cbd5e1', fontSize: 14, boxSizing: 'border-box', marginBottom: 12,
            }}
          />
        </div>

        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <button
            onClick={onClose}
            style={{
              padding: '8px 16px', borderRadius: 6, border: '1px solid #cbd5e1',
              background: '#fff', color: '#475569', fontSize: 13, cursor: 'pointer',
            }}
          >
            Cancel
          </button>
          {selectedCollection && (
            <button
              data-testid="btn-add-existing-collection"
              onClick={handleAddExisting}
              disabled={!selectedCollection || creating}
              style={{
                padding: '8px 16px', borderRadius: 6,
                border: 'none', background: selectedCollection ? '#3b82f6' : '#cbd5e1',
                color: '#fff', fontSize: 13, cursor: selectedCollection ? 'pointer' : 'not-allowed',
              }}
            >
              {creating ? 'Adding...' : 'Add'}
            </button>
          )}
          {newName.trim() && (
            <button
              data-testid="btn-create-new-collection"
              onClick={handleCreateNew}
              disabled={!newName.trim() || creating}
              style={{
                padding: '8px 16px', borderRadius: 6,
                border: 'none', background: newName.trim() ? '#10b981' : '#cbd5e1',
                color: '#fff', fontSize: 13, cursor: newName.trim() ? 'pointer' : 'not-allowed',
              }}
            >
              {creating ? 'Creating...' : 'Create & Add'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

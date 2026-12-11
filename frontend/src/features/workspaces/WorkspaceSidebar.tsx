/**
 * WorkspaceSidebar — list of workspaces with create/rename/delete actions.
 */

import { useState, useRef, useEffect } from 'react';
import type { Workspace } from '../../api/client';

interface WorkspaceSidebarProps {
  workspaces: Workspace[];
  isLoading: boolean;
  error: string | null;
  currentId: string | null;
  onCreate: () => void;
  onSelect: (ws: Workspace) => void;
  onRename: (wsId: string, name: string) => void;
  onDelete: (wsId: string) => void;
}

export function WorkspaceSidebar({
  workspaces,
  isLoading,
  error,
  currentId,
  onCreate,
  onSelect,
  onRename,
  onDelete,
}: WorkspaceSidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editingId && inputRef.current) {
      inputRef.current.focus();
      inputRef.current.select();
    }
  }, [editingId]);

  const handleRenameStart = (ws: Workspace) => {
    setEditingId(ws.id);
    setEditName(ws.name);
    setConfirmDeleteId(null);
  };

  const handleRenameSubmit = () => {
    if (editingId && editName.trim()) {
      onRename(editingId, editName.trim());
      setEditingId(null);
    }
  };

  const handleRenameKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      handleRenameSubmit();
    } else if (e.key === 'Escape') {
      setEditingId(null);
    }
  };

  const handleDeleteCancel = () => {
    setConfirmDeleteId(null);
  };

  const handleDeleteRequest = (wsId: string) => {
    setConfirmDeleteId(wsId);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Header */}
      <div
        style={{
          padding: '16px 12px',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 8,
        }}
      >
        <h2 style={{ margin: 0, fontSize: 14, fontWeight: 600, color: '#334155' }}>
          Workspaces
        </h2>
        <button
          onClick={onCreate}
          title="Create new workspace"
          style={{
            padding: '4px 10px',
            background: '#3b82f6',
            color: 'white',
            border: 'none',
            borderRadius: 4,
            cursor: 'pointer',
            fontSize: 13,
            fontWeight: 500,
            flexShrink: 0,
          }}
        >
          + New
        </button>
      </div>

      {/* Error */}
      {error && (
        <div style={{ padding: 12, color: '#ef4444', fontSize: 12 }}>
          {error}
        </div>
      )}

      {/* Workspace list */}
      <div style={{ flex: 1, overflowY: 'auto' }}>
        {isLoading ? (
          <div style={{ padding: 16, textAlign: 'center', color: '#94a3b8' }}>
            Loading...
          </div>
        ) : workspaces.length === 0 ? (
          <div style={{ padding: 16, textAlign: 'center', color: '#94a3b8', fontSize: 13 }}>
            No workspaces. Create one to get started.
          </div>
        ) : (
          <ul style={{ listStyle: 'none', margin: 0, padding: 4 }}>
            {workspaces.map((ws) => (
              <WorkspaceItem
                key={ws.id}
                workspace={ws}
                isActive={ws.id === currentId}
                isEditing={ws.id === editingId}
                editName={editName}
                confirmDelete={ws.id === confirmDeleteId}
                onSelect={() => onSelect(ws)}
                onRenameStart={() => handleRenameStart(ws)}
                onRenameSubmit={handleRenameSubmit}
                onEditNameChange={(name) => setEditName(name)}
                onKeyDown={handleRenameKeyDown}
                onInputRef={(el) => {
                  if (ws.id === editingId && el) inputRef.current = el;
                }}
                onDeleteConfirm={() => handleDeleteRequest(ws.id)}
                onDeleteCancel={handleDeleteCancel}
                onDeleteSubmit={() => onDelete(ws.id)}
              />
            ))}
          </ul>
        )}
      </div>

      {/* Footer */}
      <div
        style={{
          padding: '8px 12px',
          borderTop: '1px solid #e2e8f0',
          fontSize: 11,
          color: '#94a3b8',
        }}
      >
        {workspaces.length} workspace{workspaces.length !== 1 ? 's' : ''}
      </div>
    </div>
  );
}

// ── Workspace Item ─────────────────────────────────────────────────────────────

interface WorkspaceItemProps {
  workspace: Workspace;
  isActive: boolean;
  isEditing: boolean;
  editName: string;
  confirmDelete: boolean;
  onSelect: () => void;
  onRenameStart: () => void;
  onRenameSubmit: () => void;
  onEditNameChange: (name: string) => void;
  onKeyDown: (e: React.KeyboardEvent) => void;
  onInputRef: (el: HTMLInputElement | null) => void;
  onDeleteConfirm: () => void;
  onDeleteCancel: () => void;
  onDeleteSubmit: () => void;
}

function WorkspaceItem({
  workspace,
  isActive,
  isEditing,
  editName,
  confirmDelete,
  onSelect,
  onRenameStart,
  onRenameSubmit,
  onEditNameChange,
  onKeyDown,
  onInputRef,
  onDeleteConfirm,
  onDeleteCancel,
  onDeleteSubmit,
}: WorkspaceItemProps) {
  return (
    <li
      style={{
        background: isActive ? '#eff6ff' : 'transparent',
        borderRadius: 6,
        border: isActive ? '1px solid #bfdbfe' : '1px solid transparent',
        margin: '2px 4px',
        transition: 'background 0.1s, border-color 0.1s',
      }}
    >
      {confirmDelete ? (
        <div style={{ padding: '8px 10px' }}>
          <div style={{ fontSize: 12, marginBottom: 6 }}>
            Delete &quot;{workspace.name}&quot;?
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            <button
              onClick={onDeleteSubmit}
              style={{
                flex: 1,
                padding: '4px 8px',
                background: '#ef4444',
                color: 'white',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 11,
              }}
            >
              Delete
            </button>
            <button
              onClick={onDeleteCancel}
              style={{
                flex: 1,
                padding: '4px 8px',
                background: '#e2e8f0',
                color: '#475569',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 11,
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : isEditing ? (
        <div style={{ padding: '8px 10px' }}>
          <input
            ref={onInputRef}
            type="text"
            value={editName}
            onChange={(e) => onEditNameChange(e.target.value)}
            onBlur={onRenameSubmit}
            onKeyDown={onKeyDown}
            style={{
              width: '100%',
              padding: '4px 8px',
              fontSize: 13,
              border: '1px solid #3b82f6',
              borderRadius: 4,
              outline: 'none',
              boxSizing: 'border-box',
            }}
          />
        </div>
      ) : (
        <div
          style={{
            padding: '8px 10px',
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
          onClick={onSelect}
          onDoubleClick={onRenameStart}
        >
          <div style={{ flex: 1, minWidth: 0 }}>
            <div
              style={{
                fontSize: 13,
                fontWeight: 500,
                color: '#1e293b',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {workspace.name}
            </div>
            {workspace.description && (
              <div
                style={{
                  fontSize: 11,
                  color: '#94a3b8',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {workspace.description}
              </div>
            )}
          </div>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onRenameStart();
            }}
            title="Rename"
            style={{
              padding: '2px 6px',
              background: 'transparent',
              border: '1px solid #e2e8f0',
              borderRadius: 4,
              cursor: 'pointer',
              fontSize: 11,
              color: '#94a3b8',
              flexShrink: 0,
            }}
          >
            ✎
          </button>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onDeleteConfirm();
            }}
            title="Delete"
            style={{
              padding: '2px 6px',
              background: 'transparent',
              border: '1px solid #fee2e2',
              borderRadius: 4,
              cursor: 'pointer',
              fontSize: 11,
              color: '#ef4444',
              flexShrink: 0,
              marginLeft: 4,
            }}
          >
            ✕
          </button>
        </div>
      )}
    </li>
  );
}

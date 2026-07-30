import React, { useState, useEffect } from 'react';
import { Folder, Save, Trash2, X, Loader2 } from 'lucide-react';
import { ProjectData } from '../types';

interface ProjectsModalProps {
  isOpen: boolean;
  mode: 'save' | 'load';
  onClose: () => void;
  onSave: (name: string) => void;
  onLoad: (project: ProjectData) => void;
}

export default function ProjectsModal({ isOpen, mode, onClose, onSave, onLoad }: ProjectsModalProps) {
  const [projectName, setProjectName] = useState('');
  const [projects, setProjects] = useState<ProjectData[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (isOpen && mode === 'load') {
      fetchProjects();
    }
  }, [isOpen, mode]);

  const fetchProjects = async () => {
    setIsLoading(true);
    try {
      const res = await fetch('/api/projects');
      if (res.ok) {
        const data = await res.json();
        setProjects(data);
      }
    } catch (err) {
      console.error('Failed to fetch projects', err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleDelete = async (id: string | undefined) => {
    if (!id) return;
    try {
      const res = await fetch(`/api/projects/${id}`, { method: 'DELETE' });
      if (res.ok) {
        fetchProjects();
      }
    } catch (err) {
      console.error('Failed to delete project', err);
    }
  };

  const handleSaveSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (projectName.trim()) {
      onSave(projectName.trim());
      setProjectName('');
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4 animate-in fade-in duration-300">
      <div className="bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-2xl p-6 shadow-2xl max-w-lg w-full relative max-h-[80vh] flex flex-col">
        <button 
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
        
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-full bg-accent-gold/10 dark:bg-accent-gold/20 flex items-center justify-center shrink-0">
            {mode === 'save' ? (
              <Save className="w-5 h-5 text-accent-gold" />
            ) : (
              <Folder className="w-5 h-5 text-accent-gold" />
            )}
          </div>
          <h3 className="text-xl font-bold text-gray-900 dark:text-text-primary leading-tight font-display">
            {mode === 'save' ? 'Simpan Project' : 'Buka Project'}
          </h3>
        </div>

        {mode === 'save' ? (
          <form onSubmit={handleSaveSubmit} className="flex flex-col gap-4">
            <div>
              <label htmlFor="projectName" className="block text-sm font-medium text-gray-700 dark:text-text-muted mb-1">
                Nama Project
              </label>
              <input
                id="projectName"
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Misal: Video TikTok Viral #1"
                className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200/50 dark:border-border-primary text-gray-900 dark:text-text-primary text-sm rounded-lg focus:outline-none focus:border-accent-gold block p-3 transition-colors"
                autoFocus
                required
              />
            </div>
            <button
              type="submit"
              disabled={!projectName.trim()}
              className="w-full bg-accent-gold hover:opacity-90 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted text-gray-900 font-bold py-2.5 px-4 rounded-lg transition-all shadow-md mt-2 disabled:opacity-50 disabled:pointer-events-none font-display"
            >
              Simpan
            </button>
          </form>
        ) : (
          <div className="flex-1 overflow-y-auto min-h-[200px]">
            {isLoading ? (
              <div className="flex justify-center items-center h-32">
                <Loader2 className="w-8 h-8 text-accent-gold animate-spin" />
              </div>
            ) : projects.length > 0 ? (
              <ul className="space-y-3">
                {projects.map((p) => (
                  <li key={p.id} className="bg-white dark:bg-surface-secondary border border-gray-200/50 dark:border-border-primary rounded-xl p-4 flex items-center justify-between hover:shadow-md transition-shadow">
                    <div className="flex-1 min-w-0 mr-4">
                      <p className="text-sm font-bold text-gray-900 dark:text-text-primary truncate font-display">
                        {p.name}
                      </p>
                      <p className="text-xs text-gray-500 dark:text-text-muted mt-1 truncate">
                        {new Date(p.updatedAt).toLocaleString('id-ID')} &bull; {p.clips.length} Klip
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => onLoad(p)}
                        className="bg-accent-gold/10 hover:bg-accent-gold/20 dark:bg-accent-gold/20 dark:hover:bg-accent-gold/30 text-accent-gold px-3 py-1.5 rounded-lg text-sm font-medium transition-colors font-display"
                      >
                        Buka
                      </button>
                      <button
                        onClick={() => handleDelete(p.id)}
                        className="p-1.5 text-gray-400 hover:text-accent-teal dark:hover:text-accent-teal bg-gray-50 hover:bg-accent-teal/10 dark:bg-surface-secondary dark:hover:bg-accent-teal/20 rounded-lg transition-colors"
                        title="Hapus Project"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="flex flex-col items-center justify-center h-32 text-gray-500 dark:text-text-muted">
                <Folder className="w-10 h-10 mb-2 opacity-50 text-accent-gold" />
                <p className="text-sm">Belum ada project yang disimpan.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

import { useState, useEffect, useRef } from 'react';
import { Bot, Moon, Sun, LogOut, ChevronDown, FolderOpen, Save, Zap, Key } from 'lucide-react';

interface TopBarProps {
  onOpenSaveModal?: () => void;
  onOpenLoadModal?: () => void;
  onNewProject?: () => void;
  apiKey?: string;
  onOpenApiModal?: () => void;
  isSmartMode: boolean;
  setIsSmartMode: (val: boolean) => void;
}

export default function TopBar({ onOpenSaveModal, onOpenLoadModal, onNewProject, apiKey, onOpenApiModal, isSmartMode, setIsSmartMode }: TopBarProps) {
  const [isDark, setIsDark] = useState(false);
  const [isProjectMenuOpen, setIsProjectMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains('dark'));
    
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsProjectMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const toggleDark = () => {
    if (isDark) {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
      setIsDark(false);
    } else {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
      setIsDark(true);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('license_key');
    window.location.reload();
  };

  const handleModeToggle = () => {
    if (!isSmartMode) {
      if (!apiKey || apiKey.trim() === '') {
        onOpenApiModal?.();
        return;
      }
    }
    setIsSmartMode(!isSmartMode);
  };

  return (
    <header className="h-14 bg-white/80 dark:bg-surface-primary/80 backdrop-blur-xl shadow-sm border-b border-gray-200/50 dark:border-border-primary flex items-center justify-between px-6 z-50 sticky top-0 shrink-0 transition-colors">
      <div className="flex items-center gap-4">
        <img src="/clipoilogo.png" alt="Clipoi" className="h-7" />
        
        <div className="relative" ref={menuRef}>
          <button 
            onClick={() => setIsProjectMenuOpen(!isProjectMenuOpen)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-700 dark:text-text-primary hover:bg-gray-100 dark:hover:bg-white/5 rounded-md transition-colors"
          >
            Project
            <ChevronDown className="w-3 h-3 opacity-70" />
          </button>
 
          {isProjectMenuOpen && (
            <div className="absolute top-full left-0 mt-2 w-48 bg-white dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg shadow-xl py-1 z-50 animate-in fade-in zoom-in-95 duration-100">
              <button 
                onClick={() => {
                  setIsProjectMenuOpen(false);
                  onNewProject?.();
                }}
                className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-gray-700 dark:text-text-primary hover:bg-gray-100 dark:hover:bg-white/5 transition-colors border-b border-gray-100 dark:border-border-primary/50 mb-1"
              >
                <FolderOpen className="w-4 h-4 text-accent-gold" />
                Buat Project Baru
              </button>
              <button 
                onClick={() => {
                  setIsProjectMenuOpen(false);
                  onOpenSaveModal?.();
                }}
                className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-gray-700 dark:text-text-primary hover:bg-gray-100 dark:hover:bg-white/5 transition-colors"
              >
                <Save className="w-4 h-4 text-accent-gold" />
                Simpan Project...
              </button>
              <button 
                onClick={() => {
                  setIsProjectMenuOpen(false);
                  onOpenLoadModal?.();
                }}
                className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-gray-700 dark:text-text-primary hover:bg-gray-100 dark:hover:bg-white/5 transition-colors"
              >
                <FolderOpen className="w-4 h-4 text-accent-gold" />
                Buka Project...
              </button>
            </div>
          )}
        </div>
      </div>
      
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          {/* Toggle Mode */}
          <div className="flex items-center bg-gray-100 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-full p-1 cursor-pointer" onClick={handleModeToggle}>
            <div className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-[10px] font-bold transition-all ${!isSmartMode ? 'bg-white dark:bg-surface-primary text-gray-900 dark:text-text-primary shadow-sm' : 'text-gray-500 dark:text-text-muted'}`}>
              <Zap className="w-3 h-3" />
              <span>Fast Mode</span>
            </div>
            <div className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-[10px] font-bold transition-all ${isSmartMode ? 'bg-accent-gold text-gray-900 shadow-sm' : 'text-gray-500 dark:text-text-muted'}`}>
              <Bot className="w-3 h-3" />
              <span>Smart Mode</span>
            </div>
          </div>
          
          {/* Edit API Key Button */}
          {apiKey && (
            <button 
              onClick={onOpenApiModal}
              className="p-1.5 rounded-full text-gray-400 hover:text-accent-gold hover:bg-accent-gold/10 transition-colors"
              title="Edit API Key"
            >
              <Key className="w-4 h-4" />
            </button>
          )}
        </div>
 
        <div className="w-px h-5 bg-gray-200 dark:bg-border-primary"></div>
 
        <button onClick={toggleDark} className="text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary transition-colors">
          {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>
        
        <button onClick={handleLogout} className="text-gray-500 dark:text-text-muted hover:text-accent-teal dark:hover:text-accent-teal transition-colors">
          <LogOut className="w-4 h-4" />
        </button>
      </div>
    </header>
  );
}

import { useState, useEffect, FormEvent } from 'react';
import { Key, X, Check } from 'lucide-react';

interface ApiKeyModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (apiKey: string) => void;
  initialKey: string;
}

export default function ApiKeyModal({ isOpen, onClose, onSave, initialKey }: ApiKeyModalProps) {
  const [keyInput, setKeyInput] = useState(initialKey);

  useEffect(() => {
    if (isOpen) {
      setKeyInput(initialKey);
    }
  }, [isOpen, initialKey]);

  if (!isOpen) return null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSave(keyInput);
  };

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-[100] flex items-center justify-center p-4 animate-in fade-in duration-300">
      <div className="bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-2xl p-6 shadow-2xl max-w-md w-full relative">
        <button 
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
        
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-full bg-accent-gold/10 dark:bg-accent-gold/20 flex items-center justify-center shrink-0">
            <Key className="w-5 h-5 text-accent-gold" />
          </div>
          <h3 className="text-xl font-bold text-gray-900 dark:text-text-primary leading-tight font-display">
            Pengaturan API Key
          </h3>
        </div>
        
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div>
            <label htmlFor="apiKey" className="block text-sm font-medium text-gray-700 dark:text-text-muted mb-1">
              Gemini API Key
            </label>
            <input
              id="apiKey"
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder="Masukkan Gemini API Key Anda"
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200/50 dark:border-border-primary text-gray-900 dark:text-text-primary text-sm rounded-lg focus:outline-none focus:border-accent-gold block p-3 transition-colors"
              autoFocus
              required
            />
            <p className="mt-2 text-xs text-gray-500 dark:text-text-muted">
              API key dibutuhkan untuk menggunakan Smart Mode. Key Anda disimpan secara lokal di browser.
            </p>
          </div>
          
          <button
            type="submit"
            disabled={!keyInput.trim()}
            className="w-full flex items-center justify-center gap-2 bg-accent-gold hover:opacity-90 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted text-gray-900 font-bold py-2.5 px-4 rounded-lg transition-all shadow-md mt-2 disabled:opacity-50 disabled:pointer-events-none font-display"
          >
            <Check className="w-4 h-4" />
            Simpan API Key
          </button>
        </form>
      </div>
    </div>
  );
}

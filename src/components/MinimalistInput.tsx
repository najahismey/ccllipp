import React, { useState } from 'react';
import { Link2, Loader2, ArrowRight, AlertTriangle, Upload, X, FileVideo } from 'lucide-react';
import { VideoData } from '../types';

interface MinimalistInputProps {
  onVideoLoaded: (data: VideoData) => void;
}

export default function MinimalistInput({ onVideoLoaded }: MinimalistInputProps) {
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [isUploadingCookie, setIsUploadingCookie] = useState(false);
  const [selectedCookieFile, setSelectedCookieFile] = useState<File | null>(null);

  const handleCookieUpload = async () => {
    if (!selectedCookieFile) return;
    
    setIsUploadingCookie(true);
    const formData = new FormData();
    formData.append('cookie_file', selectedCookieFile);

    try {
      const res = await fetch('/api/upload-cookie', {
        method: 'POST',
        body: formData
      });
      
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Gagal mengunggah cookies');
      
      setShowAuthModal(false);
      setSelectedCookieFile(null);
      setError('Cookies berhasil diunggah. Silakan klik Analyze lagi.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setIsUploadingCookie(false);
    }
  };

  const handleDownload = async () => {
    if (!url.trim()) return;
    try {
      setLoading(true);
      setError('');
      
      const response = await fetch('/api/get-video', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url })
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        if (response.status === 401 && data.error === 'AUTH_REQUIRED') {
          setLoading(false);
          setShowAuthModal(true);
          return;
        }
        throw new Error(data.error || 'Gagal mengunduh video');
      }
      
      data.youtubeUrl = url;
      onVideoLoaded(data);
    } catch (err) {
      setError((err as Error).message || 'Terjadi kesalahan');
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setIsUploading(true);
      setError('');
      
      const formData = new FormData();
      formData.append('video', file);

      const response = await fetch('/api/upload-video', {
        method: 'POST',
        body: formData
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        throw new Error(data.error || 'Gagal mengunggah video');
      }
      
      onVideoLoaded(data);
    } catch (err) {
      setError((err as Error).message || 'Terjadi kesalahan saat mengunggah');
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="w-full max-w-5xl mx-auto flex flex-col justify-center min-h-[50vh] animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        
        {/* Left Column - YouTube URL */}
        <div className="md:col-span-2 bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary p-6 md:p-8 rounded-2xl flex flex-col justify-center items-start transition-colors shadow-sm">
          <div className="w-12 h-12 bg-gray-100 dark:bg-surface-secondary rounded-xl flex items-center justify-center mb-6 shadow-sm border border-gray-200/50 dark:border-border-primary">
            <Link2 className="w-6 h-6 text-accent-gold" />
          </div>
          
          <h2 className="text-xl md:text-2xl font-bold text-gray-900 dark:text-text-primary mb-2 tracking-tight font-display">Buat Klip dari YouTube</h2>
          <p className="text-sm text-gray-500 dark:text-text-muted font-medium mb-8 max-w-md">Tempel tautan video YouTube, dan biarkan AI mencari momen terbaik untuk TikTok dan Reels.</p>
          
          <div className="w-full relative group">
            <input
              type="text"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={loading}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-xl px-4 py-4 pr-36 text-sm font-medium text-gray-900 dark:text-text-primary placeholder-gray-400 dark:placeholder-text-muted/60 focus:outline-none focus:border-accent-gold transition-all shadow-inner disabled:opacity-50"
              onKeyDown={(e) => { if (e.key === 'Enter') handleDownload(); }}
            />
            <button
              onClick={handleDownload}
              disabled={loading || !url.trim()}
              className="absolute right-2 top-2 bottom-2 bg-accent-gold hover:opacity-90 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted text-gray-900 px-6 rounded-lg text-sm font-bold transition-all flex items-center justify-center gap-2 disabled:opacity-50 disabled:pointer-events-none"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin text-gray-900" />
              ) : (
                <>
                  Clip Now <ArrowRight className="w-4 h-4 text-gray-900" />
                </>
              )}
            </button>
          </div>
          
          {error && (
            <p className="mt-4 text-accent-teal text-xs font-bold bg-accent-teal/10 px-3 py-2 rounded-md border border-accent-teal/20 w-full">{error}</p>
          )}
        </div>

        {/* Right Column - Upload File Dropzone */}
        <div className="md:col-span-1 bg-white dark:bg-surface-primary p-6 rounded-2xl flex flex-col justify-center items-center text-center border-dashed border-2 border-gray-200 dark:border-border-primary hover:border-accent-gold dark:hover:border-accent-gold transition-colors relative group cursor-pointer min-h-[250px] shadow-sm">
          <input 
            type="file" 
            accept="video/*" 
            onChange={handleFileUpload}
            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
            disabled={isUploading}
          />
          {isUploading ? (
            <div className="flex flex-col items-center">
              <Loader2 className="w-10 h-10 text-accent-gold animate-spin mb-4" />
              <p className="text-sm font-bold text-gray-900 dark:text-text-primary">Mengunggah...</p>
            </div>
          ) : (
            <>
              <div className="w-14 h-14 rounded-full bg-gray-100 dark:bg-surface-secondary flex items-center justify-center mb-4 group-hover:scale-110 transition-transform">
                <FileVideo className="w-6 h-6 text-gray-400 dark:text-text-muted group-hover:text-accent-gold transition-colors" />
              </div>
              <h3 className="text-base font-bold text-gray-900 dark:text-text-primary mb-1 font-display">Upload File</h3>
              <p className="text-xs text-gray-500 dark:text-text-muted">MP4, MOV up to 1GB</p>
            </>
          )}
        </div>

      </div>

      {/* Auth Modal / Upload Cookie Modal */}
      {showAuthModal && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4 animate-in fade-in duration-300">
          <div className="bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-2xl p-6 shadow-2xl max-w-sm w-full relative">
            <button 
              onClick={() => setShowAuthModal(false)}
              className="absolute top-4 right-4 text-gray-400 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
            
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-full bg-accent-teal/15 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5 text-accent-teal" />
              </div>
              <h3 className="text-lg font-bold text-gray-900 dark:text-text-primary leading-tight font-display">Autentikasi YouTube Diperlukan</h3>
            </div>
            
            <p className="text-xs text-gray-500 dark:text-text-muted mb-6 font-medium leading-relaxed">
              Video ini diblokir oleh sistem anti-bot YouTube. Untuk melanjutkan, silakan unggah file <strong className="text-gray-900 dark:text-text-primary">cookies.txt</strong> dari browser Anda.
            </p>
            
            <div className="border-2 border-dashed border-gray-200 dark:border-border-primary rounded-xl p-6 text-center hover:bg-gray-50 dark:hover:bg-surface-secondary transition-colors mb-6 group cursor-pointer relative">
              <input 
                type="file" 
                accept=".txt" 
                onChange={(e) => setSelectedCookieFile(e.target.files?.[0] || null)}
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
                disabled={isUploadingCookie}
              />
              <Upload className="w-8 h-8 text-gray-400 dark:text-text-muted group-hover:text-accent-gold mx-auto mb-2 transition-colors" />
              <p className="text-sm font-bold text-gray-900 dark:text-text-primary mb-1">
                {selectedCookieFile ? selectedCookieFile.name : 'Pilih file cookies.txt'}
              </p>
              <p className="text-[10px] text-gray-500 dark:text-text-muted font-medium">
                Seret file ke sini atau klik untuk mencari
              </p>
            </div>
            
            <button
              onClick={handleCookieUpload}
              disabled={!selectedCookieFile || isUploadingCookie}
              className="w-full bg-accent-gold hover:opacity-90 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted text-gray-900 font-bold py-2.5 px-4 rounded-lg flex items-center justify-center gap-2 transition-all shadow-md text-sm disabled:opacity-50 disabled:pointer-events-none"
            >
              {isUploadingCookie ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin text-gray-900" /> Mengunggah...
                </>
              ) : (
                'Unggah Cookies & Lanjutkan'
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

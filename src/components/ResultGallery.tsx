import React, { useState } from 'react';
import { Download, Edit2, RotateCcw, Play, Loader2, PackageCheck } from 'lucide-react';
import { ClipResult } from '../types';

interface ResultGalleryProps {
  clips: ClipResult[];
  onEditClip: (index: number) => void;
  onReset: () => void;
}

export default function ResultGallery({ clips, onEditClip, onReset }: ResultGalleryProps) {
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [downloadAllError, setDownloadAllError] = useState('');

  const handleDownload = (url: string, title: string, e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const safeTitle = title ? title.replace(/\s+/g, '_') : 'Klip_Viral';
    window.location.href = `/api/download?url=${encodeURIComponent(url)}&title=${encodeURIComponent(safeTitle)}`;
  };

  const handleDownloadAll = async () => {
    if (clips.length === 0 || downloadingAll) return;

    setDownloadingAll(true);
    setDownloadAllError('');

    try {
      const payload = {
        clips: clips.map((c, i) => ({
          url: c.url,
          title: c.title || `Klip_Viral_${i + 1}`,
        })),
      };

      const res = await fetch('/api/download-all', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();

      if (!res.ok || !data.zip_url) {
        throw new Error(data.error || 'Gagal membuat file zip');
      }

      window.location.href = `/api/download?url=${encodeURIComponent(data.zip_url)}&title=${encodeURIComponent('Semua_Klip_Viral')}`;
    } catch (err) {
      setDownloadAllError(err instanceof Error ? err.message : 'Gagal mengunduh semua klip');
    } finally {
      setDownloadingAll(false);
    }
  };

  return (
    <div className="w-full max-w-7xl mx-auto mt-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-lg md:text-xl font-bold text-gray-900 dark:text-text-primary tracking-tight font-display">Klip Viral Anda</h2>
          <p className="text-xs md:text-sm text-gray-500 dark:text-text-muted font-medium">Siap untuk TikTok, Reels, Shorts.</p>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <div className="flex items-center gap-2">
            <button
              onClick={handleDownloadAll}
              disabled={downloadingAll || clips.length === 0}
              className="flex items-center gap-2 px-4 py-2 text-sm font-bold text-gray-900 bg-accent-gold rounded-lg hover:opacity-90 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {downloadingAll ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin text-gray-900" />
                  Menyiapkan Zip...
                </>
              ) : (
                <>
                  <PackageCheck className="w-4 h-4 text-gray-900" />
                  Unduh Semua
                </>
              )}
            </button>
            <button
              onClick={onReset}
              className="flex items-center gap-2 px-4 py-2 text-sm font-bold text-gray-700 dark:text-text-primary bg-gray-100 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg hover:bg-gray-200 dark:hover:opacity-90 transition-all shadow-sm"
            >
              <RotateCcw className="w-4 h-4" />
              Buat Baru
            </button>
          </div>
          {downloadAllError && (
            <span className="text-[11px] font-bold text-accent-teal">{downloadAllError}</span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
        {clips.map((clip, index) => (
          <div key={index} className="bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-2xl overflow-hidden group flex flex-col transition-all hover:-translate-y-1 hover:shadow-2xl">
            <div className="aspect-[9/16] bg-gray-50 dark:bg-surface-secondary relative overflow-hidden">
              <video 
                src={clip.url}
                controls 
                playsInline
                controlsList="nodownload"
                className="w-full h-full object-contain bg-black relative z-10"
              />
              
              <div className="absolute top-3 right-3 z-30 bg-white/90 dark:bg-surface-secondary/95 backdrop-blur-md px-2.5 py-1 rounded-md border border-gray-200/50 dark:border-border-primary shadow-lg flex items-center gap-1 pointer-events-none font-mono">
                <span className="text-[10px] md:text-xs font-bold text-accent-gold">
                  🔥 {clip.viralScore || 85}/100
                </span>
              </div>
              
              {/* Overlay on hover */}
              <div 
                className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300 z-20 cursor-pointer flex items-center justify-center"
                onClick={(e) => {
                  const vid = e.currentTarget.parentElement?.querySelector('video');
                  if (vid) {
                    vid.paused ? vid.play() : vid.pause();
                  }
                }}
              >
                <div className="w-12 h-12 bg-accent-gold/90 rounded-full flex items-center justify-center shadow-lg transform translate-y-4 group-hover:translate-y-0 transition-all duration-300">
                  <Play className="w-5 h-5 text-gray-900 ml-1" />
                </div>
              </div>
            </div>
            
            <div className="p-4 flex-1 flex flex-col justify-between bg-white dark:bg-surface-primary">
              <div className="mb-4">
                <h3 className="font-bold text-sm text-gray-900 dark:text-text-primary line-clamp-2 leading-snug mb-1.5 font-display" title={clip.title}>{clip.title || `Klip ${index + 1}`}</h3>
                <p className="text-[11px] font-medium text-gray-500 dark:text-text-muted line-clamp-2" title={clip.caption}>{clip.caption}</p>
              </div>
              
              <div className="flex items-center gap-2">
                <button 
                  onClick={() => onEditClip(index)}
                  className="flex-1 bg-gray-100 dark:bg-surface-secondary hover:bg-gray-200 dark:hover:opacity-90 text-gray-700 dark:text-text-primary py-2 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-colors border border-gray-200/50 dark:border-border-primary"
                >
                  <Edit2 className="w-3.5 h-3.5" />
                  Edit
                </button>
                <a 
                  href="#" 
                  onClick={(e) => handleDownload(clip.url, clip.title || `viral_clip_${index + 1}`, e)}
                  className="bg-accent-gold hover:opacity-90 text-gray-900 p-2 rounded-lg transition-colors shrink-0 shadow-sm flex items-center justify-center"
                  title="Unduh Klip"
                >
                  <Download className="w-4 h-4" />
                </a>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

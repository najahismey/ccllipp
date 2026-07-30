import { useState } from 'react';
import { Settings, Wand2, Loader2, Clock, Hash, Youtube, Type, AlertTriangle, Upload, X } from 'lucide-react';
import { VideoData, AISegment, ClipResult } from '../types';

interface ConfigPanelProps {
  videoData: VideoData;
  onClipsGenerated: (clips: ClipResult[]) => void;
  isSmartMode: boolean;
}

export default function ConfigPanel({ videoData, onClipsGenerated, isSmartMode }: ConfigPanelProps) {
  const [duration, setDuration] = useState(60);
  const [clipCount, setClipCount] = useState(3);
  const [autoSubtitle, setAutoSubtitle] = useState(true);
  const [subtitleStyle, setSubtitleStyle] = useState('hormozi');
  const [captionMode, setCaptionMode] = useState('sentence');
  const [animationStyle, setAnimationStyle] = useState('static');
  const [loading, setLoading] = useState(false);
  const [statusText, setStatusText] = useState('');
  const [error, setError] = useState('');
  
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [isUploadingCookie, setIsUploadingCookie] = useState(false);
  const [selectedCookieFile, setSelectedCookieFile] = useState<File | null>(null);

  const extractVideoID = (url: string) => {
    const regExp = /^.*(youtu\.be\/|v\/|u\/\w\/|embed\/|watch\?v=|\&v=)([^#\&\?]*).*/;
    const match = url.match(regExp);
    return (match && match[2].length === 11) ? match[2] : null;
  };
  
  const videoId = videoData.youtubeUrl ? extractVideoID(videoData.youtubeUrl) : null;
  const thumbnailUrl = videoId ? `https://img.youtube.com/vi/${videoId}/maxresdefault.jpg` : '';

  const formatDuration = (seconds: number) => {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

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
      setError('Cookies berhasil diunggah. Silakan klik Generate lagi.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setIsUploadingCookie(false);
    }
  };

  const handleGenerate = async () => {
    try {
      setLoading(true);
      setError('');
      
      setStatusText('Menganalisis Momen Viral...');
      const apiKey = isSmartMode ? (localStorage.getItem('geminiApiKey') || '') : '';
      
      const response = await fetch('/api/analyze-video', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          url: videoData.youtubeUrl || videoData.download_url,
          clip_count: clipCount,
          duration: duration,
          gemini_api_key: apiKey
        })
      });
      
      const segments: AISegment[] = await response.json();
      if (!response.ok) {
        if (response.status === 401 && (segments as any).error === 'AUTH_REQUIRED') {
          setLoading(false);
          setShowAuthModal(true);
          return;
        }
        throw new Error((segments as any).error || 'Gagal menganalisis video');
      }
      
      if (!Array.isArray(segments)) {
        throw new Error('Format respons AI tidak valid');
      }

      const generatedClips: ClipResult[] = [];
      for (let i = 0; i < segments.length; i++) {
        setStatusText(`Memotong Klip ${i + 1} dari ${segments.length}...`);
        const segment = segments[i];
        const clipDuration = segment.end - segment.start;

        const trimResponse = await fetch('/api/trim-video', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            video_url: videoData.download_url,
            start: segment.start,
            duration: clipDuration
          })
        });

        const trimData = await trimResponse.json();
        if (!trimResponse.ok) {
           throw new Error(trimData.error || 'Gagal memotong video pada backend');
        }

        let final_url = trimData.download_url;
        let srt_content = '';
        let jobResult: any = null;

        if (autoSubtitle) {
          setStatusText(`Memasang Subtitle Klip ${i + 1}...`);
          const renderResponse = await fetch('/api/render-clip', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              clip_url: trimData.download_url,
              settings: {
                teks: {
                  autoSubtitle: true,
                  textStyle: subtitleStyle,
                  caption_style: captionMode,
                  animationStyle: animationStyle
                },
                visual: {
                  layoutType: 'auto',
                  zoom: 1.0,
                  pan: 0
                }
              }
            })
          });

          const renderData = await renderResponse.json();
          if (!renderResponse.ok) {
             throw new Error(renderData.error || 'Gagal memulai render subtitle');
          }
          
          const jobId = renderData.job_id;
          
          while (true) {
            await new Promise(resolve => setTimeout(resolve, 2000));
            const statusRes = await fetch(`/api/job-status/${jobId}`);
            const statusData = await statusRes.json();
            
            if (statusData.status === 'done') {
              jobResult = statusData;
              break;
            } else if (statusData.status === 'failed') {
              throw new Error(statusData.error || 'Gagal merender subtitle video');
            } else {
              setStatusText(`Memasang Subtitle Klip ${i + 1}... ${statusData.progress}%`);
            }
          }
          
          final_url = jobResult.result_url;
          srt_content = jobResult.srt_content || '';
        }

        const srt_sentence = jobResult?.srt_sentence || srt_content;
        const srt_word = jobResult?.srt_word || srt_content;
        const srt_two_words = jobResult?.srt_two_words || srt_content;
        const srt_ass = jobResult?.srt_ass || srt_content;

        generatedClips.push({
          url: final_url,
          raw_url: trimData.download_url,
          title: segment.title,
          caption: segment.caption,
          srtContent: srt_content,
          srtSentence: srt_sentence,
          srtWord: srt_word,
          srtTwoWords: srt_two_words,
          srtAss: srt_ass,
          viralScore: segment.viral_score || 75
        });
      }
      
      onClipsGenerated(generatedClips);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-5xl mx-auto flex flex-col gap-4 animate-in fade-in slide-in-from-bottom-4 duration-500 my-4">
      <div className="bg-white/80 dark:bg-surface-primary/80 backdrop-blur-xl border border-gray-200/50 dark:border-border-primary/50 rounded-2xl p-2.5 shadow-lg flex items-center gap-3 transition-colors">
        {thumbnailUrl ? (
          <img src={thumbnailUrl} alt="Thumbnail" className="w-24 aspect-video object-cover rounded-xl shadow-sm" />
        ) : (
          <div className="w-24 aspect-video bg-gray-100 dark:bg-surface-secondary rounded-xl flex items-center justify-center">
            <Youtube className="w-6 h-6 text-gray-400" />
          </div>
        )}
        <div className="flex-1 min-w-0 pr-2">
          <h3 className="font-bold text-xs text-gray-900 dark:text-text-primary truncate mb-1 font-display">{videoData.title}</h3>
          <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-gray-200 dark:border-border-primary bg-gray-50 dark:bg-surface-secondary text-gray-600 dark:text-text-primary text-[10px] font-semibold font-mono">
            <Clock className="w-3 h-3" />
            {formatDuration(videoData.duration)}
          </div>
        </div>
      </div>
      
      <div className="bg-white/80 dark:bg-surface-primary/80 backdrop-blur-xl border border-gray-200/50 dark:border-border-primary/50 rounded-2xl p-5 shadow-xl transition-colors">
        <h2 className="text-sm font-bold text-gray-900 dark:text-text-primary mb-4 flex items-center gap-1.5 font-display">
          <Settings className="w-4 h-4 text-accent-gold" /> Pengaturan Klip
        </h2>
        
        <div className="grid grid-cols-2 gap-4 mb-6">
          <div className="space-y-1.5">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted flex items-center gap-1.5 uppercase tracking-wider">
              <Clock className="w-3 h-3 text-gray-400" /> Durasi per klip
            </label>
            <div className="relative">
              <input 
                type="number" 
                value={duration} 
                onChange={(e) => setDuration(Number(e.target.value))}
                disabled={loading}
                className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors disabled:opacity-50 font-mono"
              />
              <span className="absolute right-3 top-2.5 text-[10px] font-bold text-gray-400">detik</span>
            </div>
          </div>
          
          <div className="space-y-1.5">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted flex items-center gap-1.5 uppercase tracking-wider">
              <Hash className="w-3 h-3 text-gray-400" /> Jumlah Klip
            </label>
            <div className="relative">
              <input 
                type="number" 
                value={clipCount} 
                onChange={(e) => setClipCount(Number(e.target.value))}
                disabled={loading}
                className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors disabled:opacity-50 font-mono"
              />
              <span className="absolute right-3 top-2.5 text-[10px] font-bold text-gray-400">klip</span>
            </div>
          </div>
          
          <div className="space-y-1.5 flex items-center justify-between col-span-2 sm:col-span-1 bg-gray-50 dark:bg-surface-secondary p-3 rounded-lg border border-gray-200 dark:border-border-primary">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted uppercase tracking-wider cursor-pointer select-none" onClick={() => !loading && setAutoSubtitle(!autoSubtitle)}>
              Auto Subtitle
            </label>
            <button
              type="button"
              disabled={loading}
              onClick={() => setAutoSubtitle(!autoSubtitle)}
              className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors focus:outline-none disabled:opacity-50 ${autoSubtitle ? 'bg-accent-gold' : 'bg-gray-300 dark:bg-surface-primary'}`}
            >
              <span className={`inline-block h-3 w-3 transform rounded-full bg-white transition-transform ${autoSubtitle ? 'translate-x-5' : 'translate-x-1'}`} />
            </button>
          </div>
          
          <div className="space-y-1.5 col-span-2 sm:col-span-1">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted flex items-center gap-1.5 uppercase tracking-wider">
              <Type className="w-3 h-3 text-gray-400" /> Gaya Caption
            </label>
            <select
              value={subtitleStyle}
              onChange={(e) => setSubtitleStyle(e.target.value)}
              disabled={!autoSubtitle || loading}
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors disabled:opacity-50"
            >
              <option value="hormozi">Hormozi (Bold, Outline)</option>
              <option value="minimalis">Minimalis (White)</option>
              <option value="yellow_box">Yellow Box</option>
            </select>
          </div>
          
          <div className="space-y-1.5 col-span-2 sm:col-span-1">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted flex items-center gap-1.5 uppercase tracking-wider">
              <Type className="w-3 h-3 text-gray-400" /> Mode Kemunculan
            </label>
            <select
              value={captionMode}
              onChange={(e) => setCaptionMode(e.target.value)}
              disabled={!autoSubtitle || loading}
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors disabled:opacity-50"
            >
              <option value="sentence">Per Kalimat (Klasik)</option>
              <option value="word_by_word">Per Kata (Viral / Hormozi)</option>
              <option value="two_words">Per Dua Kata (Balance)</option>
            </select>
          </div>
 
          <div className="space-y-1.5 col-span-2 sm:col-span-1">
            <label className="text-[10px] font-bold text-gray-700 dark:text-text-muted flex items-center gap-1.5 uppercase tracking-wider">
              <Type className="w-3 h-3 text-gray-400" /> Animasi Teks
            </label>
            <select
              value={animationStyle}
              onChange={(e) => setAnimationStyle(e.target.value)}
              disabled={!autoSubtitle || loading}
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors disabled:opacity-50"
            >
              <option value="static">Tanpa Animasi</option>
              <option value="pop">Pop-up & Bounce (Hormozi Style)</option>
              <option value="fade">Fade-in & Smooth</option>
              <option value="typewriter">Efek Ketik (Tipe Mesin Tik)</option>
            </select>
          </div>
        </div>
        
        {error && (
          <p className="mb-4 text-accent-teal text-[10px] font-bold bg-accent-teal/10 px-3 py-2 rounded-lg border border-accent-teal/20">{error}</p>
        )}
        
        <button
          onClick={handleGenerate}
          disabled={loading}
          className="w-full bg-accent-gold hover:opacity-90 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted text-gray-900 font-bold py-2.5 px-4 rounded-lg flex items-center justify-center gap-2 transition-all shadow-md text-xs disabled:opacity-50 disabled:pointer-events-none"
        >
          {loading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin text-gray-900" />
              {statusText}
            </>
          ) : (
            <>
              <Wand2 className="w-4 h-4 text-gray-900" />
              Generate Klip Viral
            </>
          )}
        </button>
      </div>
 
      {/* Auth Modal / Upload Cookie Modal */}
      {showAuthModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4 animate-in fade-in duration-300">
          <div className="bg-white/90 dark:bg-surface-primary/95 backdrop-blur-xl border border-gray-200/50 dark:border-border-primary rounded-2xl p-6 shadow-2xl max-w-sm w-full relative">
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
              Video ini diblokir oleh sistem anti-bot YouTube. Untuk melanjutkan, silakan unggah file <strong className="text-gray-900 dark:text-text-primary">cookies.txt</strong> dari browser Anda (gunakan ekstensi seperti 'Get cookies.txt LOCALLY').
            </p>
            
            <div className="border-2 border-dashed border-gray-200 dark:border-border-primary rounded-xl p-6 text-center hover:bg-gray-50 dark:hover:bg-surface-secondary transition-colors mb-6 group cursor-pointer relative">
              <input 
                type="file" 
                accept=".txt" 
                onChange={(e) => setSelectedCookieFile(e.target.files?.[0] || null)}
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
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

import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  X, Save, Loader2, Maximize2, Type,
  MessageSquare, Hash, Download, Crop as CropIcon,
  Plus, Trash2, Wand2, Hand
} from 'lucide-react';
import { motion } from 'motion/react';
import { ClipResult, ClipSettings, VisualKeyframe } from '../types';
import { useAsyncJob } from '../hooks/useAsyncJob';

interface ProEditorProps {
  clip: ClipResult;
  onClose: () => void;
  onSave: (newClip: ClipResult) => void;
}

// Keyframe versi lokal di UI, ditambah `id` biar gampang di-track React
// (id ini TIDAK dikirim ke backend, dibuang lagi sebelum request render).
interface LocalKeyframe extends VisualKeyframe {
  id: string;
}

const genId = () => Math.random().toString(36).slice(2, 10);
const clamp = (v: number, min: number, max: number) => Math.min(Math.max(v, min), max);

// Interpolasi linear X/Y/Zoom di waktu tertentu berdasarkan daftar keyframe
// (dipakai supaya kotak crop di preview selalu menunjukkan posisi yang
// akurat sesuai posisi playhead, bukan cuma posisi keyframe terakhir yang diedit).
function interpolateKeyframes(time: number, kfs: LocalKeyframe[]) {
  if (kfs.length === 0) return { x: 0.5, y: 0.5, zoom: 1 };
  const sorted = [...kfs].sort((a, b) => a.time - b.time);
  if (time <= sorted[0].time) return sorted[0];
  if (time >= sorted[sorted.length - 1].time) return sorted[sorted.length - 1];

  for (let i = 0; i < sorted.length - 1; i++) {
    const a = sorted[i];
    const b = sorted[i + 1];
    if (time >= a.time && time <= b.time) {
      const span = Math.max(1e-6, b.time - a.time);
      const t = (time - a.time) / span;
      return {
        x: a.x + (b.x - a.x) * t,
        y: a.y + (b.y - a.y) * t,
        zoom: a.zoom + (b.zoom - a.zoom) * t,
      };
    }
  }
  return sorted[sorted.length - 1];
}

// Hitung bounding box video yang SEBENARNYA tampil di dalam container saat
// object-fit: contain (video di-letterbox di tengah). Dibutuhkan supaya
// kotak crop overlay bisa digambar tepat di atas piksel video asli.
function getContainRect(containerW: number, containerH: number, videoW: number, videoH: number) {
  if (!containerW || !containerH || !videoW || !videoH) {
    return { width: containerW, height: containerH, left: 0, top: 0 };
  }
  const containerRatio = containerW / containerH;
  const videoRatio = videoW / videoH;
  if (videoRatio > containerRatio) {
    const width = containerW;
    const height = containerW / videoRatio;
    return { width, height, left: 0, top: (containerH - height) / 2 };
  } else {
    const height = containerH;
    const width = containerH * videoRatio;
    return { width, height, left: (containerW - width) / 2, top: 0 };
  }
}

export default function ProEditor({ clip, onClose, onSave }: ProEditorProps) {
  const [activeTab, setActiveTab] = useState<'crop' | 'subtitles' | 'watermark' | 'social'>('subtitles');
  const [showSafeZones, setShowSafeZones] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [showSuccess, setShowSuccess] = useState(false);

  const [srtSentenceData, setSrtSentenceData] = useState(clip.srtSentence || clip.srtContent || '');
  const [srtWordData, setSrtWordData] = useState(clip.srtWord || clip.srtContent || '');
  const [srtTwoWordsData, setSrtTwoWordsData] = useState(clip.srtTwoWords || clip.srtContent || '');
  const [subtitleStyle, setSubtitleStyle] = useState('hormozi');
  const [captionMode, setCaptionMode] = useState(clip.srtWord && clip.srtContent === clip.srtWord ? 'word_by_word' : (clip.srtTwoWords && clip.srtContent === clip.srtTwoWords ? 'two_words' : 'sentence'));
  const [srtContent, setSrtContent] = useState(clip.srtContent || '');
  const [animationStyle, setAnimationStyle] = useState('static');
  const [subColor, setSubColor] = useState('#ffffff');
  const [subSize, setSubSize] = useState(60);
  const [subMarginV, setSubMarginV] = useState(150);
  const [currentTime, setCurrentTime] = useState(0);
  const [videoDuration, setVideoDuration] = useState(0);
  const [videoNatural, setVideoNatural] = useState({ w: 0, h: 0 });

  const [watermark, setWatermark] = useState('');
  const [wmColor, setWmColor] = useState('#ffffff');
  const [wmX, setWmX] = useState(20);
  const [wmY, setWmY] = useState(20);
  const [wmSize, setWmSize] = useState(40);

  const [copied, setCopied] = useState(false);
  const [socialCaption, setSocialCaption] = useState(`${clip.title}\n\n${clip.caption}\n\n#viral #trending #fyp`);

  // --- STATE FITUR CROP MANUAL (KEYFRAME) ---
  const [visualMode, setVisualMode] = useState<'auto' | 'manual'>('auto');
  const [keyframes, setKeyframes] = useState<LocalKeyframe[]>([]);
  const [selectedKfId, setSelectedKfId] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement>(null);
  const previewContainerRef = useRef<HTMLDivElement>(null);
  const timelineTrackRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{
    kind: 'move' | 'resize';
    kfId: string;
    startClientX: number;
    startClientY: number;
    startX: number;
    startY: number;
    startZoom: number;
  } | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const { status, progress, resultUrl, srtContent: newSrtContent, srtSentence: newSrtSentence, srtWord: newSrtWord, srtTwoWords: newSrtTwoWords, srtAss: newSrtAss, error: jobError } = useAsyncJob(jobId);

  useEffect(() => {
    const el = document.getElementById('pro-editor-section');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    }
  }, []);

  useEffect(() => {
    if (jobId) {
      if (status === 'done') {
        const finalSrt = newSrtContent || srtContent;
        const finalSentence = newSrtSentence || srtSentenceData || finalSrt;
        const finalWord = newSrtWord || srtWordData || finalSrt;
        const finalTwoWords = newSrtTwoWords || srtTwoWordsData || finalSrt;
        const finalAss = newSrtAss || finalSrt;

        if (newSrtSentence) setSrtSentenceData(newSrtSentence);
        if (newSrtWord) setSrtWordData(newSrtWord);
        if (newSrtTwoWords) setSrtTwoWordsData(newSrtTwoWords);

        if (resultUrl) {
          onSave({
            ...clip,
            url: resultUrl,
            srtContent: finalSrt,
            srtSentence: finalSentence,
            srtWord: finalWord,
            srtTwoWords: finalTwoWords,
            srtAss: finalAss
          });
        }
        setShowSuccess(true);
        setSaving(false);
        setJobId(null);
        setTimeout(() => setShowSuccess(false), 3000);
      } else if (status === 'failed') {
        setError(jobError || 'Gagal merender klip.');
        setSaving(false);
        setJobId(null);
      }
    }
  }, [status, resultUrl, newSrtContent, newSrtSentence, newSrtWord, newSrtTwoWords, newSrtAss, jobError, jobId, clip, srtContent, srtSentenceData, srtWordData, srtTwoWordsData, onSave]);

  const parseSrt = (srt: string) => {
    try {
      return srt.trim().split(/\n\s*\n/).map(block => {
        const lines = block.split('\n');
        if (lines.length >= 3) {
          const [startStr, endStr] = lines[1].split(' --> ');
          const timeToSec = (t: string) => {
            const [h, m, s_ms] = t.split(':');
            const [s, ms] = s_ms.split(',');
            return (parseInt(h) * 3600) + (parseInt(m) * 60) + parseInt(s) + (parseInt(ms) / 1000);
          };
          return { start: timeToSec(startStr), end: timeToSec(endStr), text: lines.slice(2).join('\n') };
        }
        return null;
      }).filter(Boolean);
    } catch (e) { return []; }
  };

  const previewSrtContent = !srtContent.includes('-->') ? (srtWordData || srtSentenceData || srtContent) : srtContent;
  const parsedSrt = parseSrt(previewSrtContent);
  const activeSub = parsedSrt.find(s => s && currentTime >= s.start && currentTime <= s.end);

  const getSubtitleStyle = (): React.CSSProperties => {
    const base: React.CSSProperties = { color: subColor, textAlign: 'center', whiteSpace: 'pre-wrap', lineHeight: '1.2' };
    if (subtitleStyle === 'hormozi') {
      return { ...base, fontFamily: 'Arial, sans-serif', fontWeight: '900', textTransform: 'uppercase', WebkitTextStroke: '0.04em black', filter: 'drop-shadow(0.1em 0.1em 0px rgba(0,0,0,0.8))', fontSize: '1.2em' };
    }
    if (subtitleStyle === 'yellow_box') {
      return { ...base, color: 'black', backgroundColor: subColor, fontFamily: 'Arial, sans-serif', fontWeight: 'bold', padding: '0.1em 0.3em', borderRadius: '4px' };
    }
    return { ...base, fontFamily: 'Arial, sans-serif', textShadow: '0px 0px 4px rgba(0,0,0,0.8)' };
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(socialCaption);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = (e: React.MouseEvent) => {
    e.preventDefault();
    const targetUrl = resultUrl || clip.url;
    const safeTitle = clip.title ? clip.title.replace(/\s+/g, '_') + '_edited' : 'hasil_edit';
    window.location.href = `/api/download?url=${encodeURIComponent(targetUrl)}&title=${encodeURIComponent(safeTitle)}`;
  };

  // ==========================================
  // FITUR CROP MANUAL (KEYFRAME)
  // ==========================================

  const selectedKf = keyframes.find(k => k.id === selectedKfId) || null;
  // Kalau ada keyframe yang lagi dipilih, kotak crop nunjukin NILAI PERSIS keyframe itu
  // (biar bisa diedit presisi). Kalau tidak ada yang dipilih, kotak nunjukin hasil
  // interpolasi otomatis di posisi playhead saat ini (preview WYSIWYG).
  const displayedCrop = selectedKf
    ? { x: selectedKf.x, y: selectedKf.y, zoom: selectedKf.zoom }
    : interpolateKeyframes(currentTime, keyframes);

  const resolveOrCreateActiveKeyframeId = useCallback((): string => {
    if (selectedKfId && keyframes.some(k => k.id === selectedKfId)) {
      return selectedKfId;
    }
    const existing = keyframes.find(k => Math.abs(k.time - currentTime) < 0.05);
    if (existing) {
      setSelectedKfId(existing.id);
      return existing.id;
    }
    const base = interpolateKeyframes(currentTime, keyframes);
    const newId = genId();
    const newKf: LocalKeyframe = { id: newId, time: currentTime, x: base.x, y: base.y, zoom: base.zoom };
    setKeyframes(prev => [...prev, newKf]);
    setSelectedKfId(newId);
    return newId;
  }, [selectedKfId, currentTime, keyframes]);

  const addOrUpdateKeyframeAtCurrentTime = useCallback((patch: Partial<VisualKeyframe>) => {
    const kfId = resolveOrCreateActiveKeyframeId();
    setKeyframes(prev => prev.map(k => k.id === kfId ? { ...k, ...patch } : k));
  }, [resolveOrCreateActiveKeyframeId]);

  const handleAddKeyframeButton = () => {
    const existing = keyframes.find(k => Math.abs(k.time - currentTime) < 0.05);
    if (existing) {
      setSelectedKfId(existing.id);
      return;
    }
    const base = interpolateKeyframes(currentTime, keyframes);
    const newId = genId();
    const newKf: LocalKeyframe = { id: newId, time: currentTime, x: base.x, y: base.y, zoom: base.zoom };
    setKeyframes(prev => [...prev, newKf]);
    setSelectedKfId(newId);
  };

  const handleDeleteSelectedKeyframe = () => {
    if (!selectedKfId) return;
    setKeyframes(prev => prev.filter(k => k.id !== selectedKfId));
    setSelectedKfId(null);
  };

  const handleSelectKeyframe = (id: string) => {
    setSelectedKfId(id);
    const kf = keyframes.find(k => k.id === id);
    if (kf && videoRef.current) {
      videoRef.current.currentTime = kf.time;
      setCurrentTime(kf.time);
    }
  };

  // --- Drag kotak crop di preview (geser = ubah X/Y, handle pojok = ubah zoom) ---
  const handleBoxPointerDown = (e: React.PointerEvent, kind: 'move' | 'resize') => {
    if (visualMode !== 'manual') return;
    e.preventDefault();
    e.stopPropagation();

    // Tentukan SATU kali di awal drag, keyframe mana yang sedang diedit --
    // supaya event pointermove berikutnya (yang closure-nya bisa jadi "basi"
    // relatif ke re-render) tetap konsisten update keyframe yang SAMA,
    // bukan malah bikin keyframe baru berkali-kali tiap pointermove.
    const kfId = resolveOrCreateActiveKeyframeId();

    dragRef.current = {
      kind,
      kfId,
      startClientX: e.clientX,
      startClientY: e.clientY,
      startX: displayedCrop.x,
      startY: displayedCrop.y,
      startZoom: displayedCrop.zoom,
    };
    window.addEventListener('pointermove', handleWindowPointerMove);
    window.addEventListener('pointerup', handleWindowPointerUp);
  };

  const handleWindowPointerMove = useCallback((e: PointerEvent) => {
    const drag = dragRef.current;
    if (!drag || !drag.kfId || !previewContainerRef.current) return;

    const rect = previewContainerRef.current.getBoundingClientRect();
    const contain = getContainRect(rect.width, rect.height, videoNatural.w || 16, videoNatural.h || 9);
    if (contain.width === 0 || contain.height === 0) return;

    const dxPx = e.clientX - drag.startClientX;
    const dyPx = e.clientY - drag.startClientY;
    const kfId = drag.kfId;

    if (drag.kind === 'move') {
      const dxNorm = dxPx / contain.width;
      const dyNorm = dyPx / contain.height;
      const newX = clamp(drag.startX + dxNorm, 0, 1);
      const newY = clamp(drag.startY + dyNorm, 0, 1);
      setKeyframes(prev => prev.map(k => k.id === kfId ? { ...k, x: newX, y: newY } : k));
    } else if (drag.kind === 'resize') {
      // Geser pojok kanan-bawah keluar -> box makin besar -> zoom makin kecil (min 1)
      // Geser ke dalam -> box makin kecil -> zoom makin besar.
      const dxNorm = dxPx / contain.width;
      const zoomDelta = -dxNorm * 4; // sensitivitas drag
      const newZoom = Math.max(1, Math.min(6, drag.startZoom + zoomDelta));
      setKeyframes(prev => prev.map(k => k.id === kfId ? { ...k, zoom: newZoom } : k));
    }
  }, [videoNatural]);

  const handleWindowPointerUp = useCallback(() => {
    dragRef.current = null;
    window.removeEventListener('pointermove', handleWindowPointerMove);
    window.removeEventListener('pointerup', handleWindowPointerUp);
  }, [handleWindowPointerMove]);

  useEffect(() => {
    return () => {
      window.removeEventListener('pointermove', handleWindowPointerMove);
      window.removeEventListener('pointerup', handleWindowPointerUp);
    };
  }, [handleWindowPointerMove, handleWindowPointerUp]);
  
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Hanya aktifkan jika sedang di tab crop dan tidak sedang mengetik di input text
      if (e.code === 'Space' && activeTab === 'crop' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault();
        if (videoRef.current) {
          videoRef.current.paused ? videoRef.current.play() : videoRef.current.pause();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [activeTab]);

  // --- Scrub timeline (klik/drag di bar timeline untuk seek) ---
  const seekFromClientX = (clientX: number) => {
    if (!timelineTrackRef.current || !videoRef.current || videoDuration <= 0) return;
    const rect = timelineTrackRef.current.getBoundingClientRect();
    const frac = clamp((clientX - rect.left) / rect.width, 0, 1);
    const t = frac * videoDuration;
    videoRef.current.currentTime = t;
    setCurrentTime(t);
  };

  const handleTimelinePointerDown = (e: React.PointerEvent) => {
    seekFromClientX(e.clientX);
    const onMove = (ev: PointerEvent) => seekFromClientX(ev.clientX);
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  // --- Drag posisi keyframe (diamond) di timeline untuk ubah waktunya ---
  const handleKeyframeMarkerPointerDown = (e: React.PointerEvent, kfId: string) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedKfId(kfId);
    const onMove = (ev: PointerEvent) => {
      if (!timelineTrackRef.current || videoDuration <= 0) return;
      const rect = timelineTrackRef.current.getBoundingClientRect();
      const frac = clamp((ev.clientX - rect.left) / rect.width, 0, 1);
      const t = frac * videoDuration;
      setKeyframes(prev => prev.map(k => k.id === kfId ? { ...k, time: t } : k));
      if (videoRef.current) videoRef.current.currentTime = t;
      setCurrentTime(t);
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  const handleApply = async () => {
    try {
      setSaving(true);
      setError('');
      setShowSuccess(false);
      setJobId(null);

      const r = subColor.slice(1, 3);
      const g = subColor.slice(3, 5);
      const b = subColor.slice(5, 7);
      const assColor = `&H00${b}${g}${r}`;

      const visual: ClipSettings['visual'] = visualMode === 'manual' && keyframes.length > 0
        ? {
            layoutType: 'manual',
            mode: 'manual',
            zoom: 1.0,
            pan: 0,
            keyframes: keyframes
              .slice()
              .sort((a, b) => a.time - b.time)
              .map(({ id, ...kf }) => kf), // buang `id`, backend cuma butuh time/x/y/zoom
          }
        : { layoutType: 'auto', mode: 'auto', zoom: 1.0, pan: 0 };

      const settings: ClipSettings = {
        visual,
        teks: {
          autoSubtitle: true,
          textStyle: subtitleStyle,
          caption_style: captionMode,
          animationStyle: animationStyle,
          watermark: watermark,
          srtContent: srtContent,
          subColor: assColor,
          subSize: subSize,
          subMarginV: subMarginV,
          wmColor: wmColor,
          wmX: wmX,
          wmY: wmY,
          wmSize: wmSize
        }
      };

      const response = await fetch('/api/render-clip', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          clip_url: clip.raw_url || clip.url,
          settings: settings
        })
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.error || 'Failed to render video');
      }

      const data = await response.json();
      setJobId(data.job_id);
    } catch (err) {
      setError((err as Error).message);
      setSaving(false);
    }
  };

  const renderAnimatedSubtitle = () => {
    if (!activeSub) return null;

    const style = getSubtitleStyle();

    if (animationStyle === 'pop') {
      return (
        <motion.span
          key={activeSub.text}
          style={style}
          initial={{ scale: 0.7, opacity: 0 }}
          animate={{ scale: [0.7, 1.25, 1], opacity: 1 }}
          transition={{ duration: 0.2, ease: 'easeOut' }}
          className="inline-block"
        >
          {activeSub.text}
        </motion.span>
      );
    }

    if (animationStyle === 'fade') {
      return (
        <motion.span
          key={activeSub.text}
          style={style}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: 'easeOut' }}
          className="inline-block"
        >
          {activeSub.text}
        </motion.span>
      );
    }

    if (animationStyle === 'typewriter') {
      const chars = activeSub.text.split('');
      return (
        <span style={style} className="inline-block">
          {chars.map((char, index) => (
            <motion.span
              key={`${activeSub.text}-${index}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: index * 0.05, duration: 0.01 }}
            >
              {char}
            </motion.span>
          ))}
        </span>
      );
    }

    return <span style={style}>{activeSub.text}</span>;
  };

  const isCropEditing = activeTab === 'crop' && visualMode === 'manual';

  return (
    <div id="pro-editor-section" className="w-full mt-8 flex flex-col gap-4 animate-in fade-in duration-300">
      <div className="w-full bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-2xl overflow-hidden flex flex-col md:flex-row transition-colors">

        {/* Left Side: Controls */}
        <div className="w-full md:w-[320px] bg-white dark:bg-surface-primary flex flex-col shrink-0 border-r border-gray-200/50 dark:border-border-primary z-10 transition-colors">
          <div className="p-3 md:p-4 border-b border-gray-200/50 dark:border-border-primary flex items-center justify-between">
            <h2 className="text-sm font-bold text-gray-900 dark:text-text-primary tracking-tight font-display">Pro Editor</h2>
            <button onClick={onClose} className="p-1.5 hover:bg-gray-100 dark:hover:bg-surface-secondary rounded-md transition-colors text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex p-1.5 gap-1 bg-gray-50 dark:bg-surface-secondary border-b border-gray-200/50 dark:border-border-primary transition-colors">
            <button
              onClick={() => setActiveTab('crop')}
              className={`flex-1 py-1.5 text-[10px] font-bold rounded-md transition-all flex items-center justify-center gap-1 ${
                activeTab === 'crop' ? 'bg-white dark:bg-surface-primary text-accent-gold border border-gray-200/50 dark:border-border-primary shadow-sm font-display' : 'text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary'
              }`}
            >
              <CropIcon className="w-3 h-3" /> Crop
            </button>
            <button
              onClick={() => setActiveTab('subtitles')}
              className={`flex-1 py-1.5 text-[10px] font-bold rounded-md transition-all flex items-center justify-center gap-1 ${
                activeTab === 'subtitles' ? 'bg-white dark:bg-surface-primary text-accent-gold border border-gray-200/50 dark:border-border-primary shadow-sm font-display' : 'text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary'
              }`}
            >
              <MessageSquare className="w-3 h-3" /> Subtitles
            </button>
            <button
              onClick={() => setActiveTab('watermark')}
              className={`flex-1 py-1.5 text-[10px] font-bold rounded-md transition-all flex items-center justify-center gap-1 ${
                activeTab === 'watermark' ? 'bg-white dark:bg-surface-primary text-accent-gold border border-gray-200/50 dark:border-border-primary shadow-sm font-display' : 'text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary'
              }`}
            >
              <Type className="w-3 h-3" /> Text
            </button>
            <button
              onClick={() => setActiveTab('social')}
              className={`flex-1 py-1.5 text-[10px] font-bold rounded-md transition-all flex items-center justify-center gap-1 ${
                activeTab === 'social' ? 'bg-white dark:bg-surface-primary text-accent-gold border border-gray-200/50 dark:border-border-primary shadow-sm font-display' : 'text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary'
              }`}
            >
              <Hash className="w-3 h-3" /> Social
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            {activeTab === 'crop' && (
              <div className="space-y-4 animate-in fade-in slide-in-from-right-2 duration-300">
                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={() => setVisualMode('auto')}
                    className={`py-2.5 rounded-lg text-[10px] font-bold flex flex-col items-center justify-center gap-1 border transition-colors ${
                      visualMode === 'auto'
                        ? 'bg-accent-gold text-gray-900 border-accent-gold font-display'
                        : 'bg-gray-50 dark:bg-surface-secondary text-gray-500 dark:text-text-muted border-gray-200 dark:border-border-primary hover:text-gray-900 dark:hover:text-text-primary'
                    }`}
                  >
                    <Wand2 className="w-3.5 h-3.5" />
                    Otomatis
                  </button>
                  <button
                    onClick={() => setVisualMode('manual')}
                    className={`py-2.5 rounded-lg text-[10px] font-bold flex flex-col items-center justify-center gap-1 border transition-colors ${
                      visualMode === 'manual'
                        ? 'bg-accent-gold text-gray-900 border-accent-gold font-display'
                        : 'bg-gray-50 dark:bg-surface-secondary text-gray-500 dark:text-text-muted border-gray-200 dark:border-border-primary hover:text-gray-900 dark:hover:text-text-primary'
                    }`}
                  >
                    <Hand className="w-3.5 h-3.5" />
                    Manual
                  </button>
                </div>

                {visualMode === 'auto' ? (
                  <p className="text-[10px] font-medium text-gray-500 dark:text-text-muted leading-relaxed bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-3">
                    Crop mengikuti wajah secara otomatis (Face Tracking). Kalau tidak ada wajah terdeteksi, otomatis pakai center-crop. Pilih <b>Manual</b> untuk atur posisi &amp; zoom sendiri lewat keyframe.
                  </p>
                ) : (
                  <>
                    <button
                      onClick={handleAddKeyframeButton}
                      className="w-full bg-gray-100 dark:bg-surface-secondary hover:bg-gray-200 dark:hover:opacity-90 text-gray-700 dark:text-text-primary py-2 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-colors border border-gray-200 dark:border-border-primary"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Tambah Keyframe di {currentTime.toFixed(1)}s
                    </button>

                    {keyframes.length === 0 && (
                      <p className="text-[10px] font-medium text-gray-500 dark:text-text-muted leading-relaxed bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-3">
                        Belum ada keyframe. Klik tombol di atas, atau langsung geser/tarik kotak crop di preview kanan untuk mulai.
                      </p>
                    )}

                    {keyframes.length > 0 && (
                      <div className="space-y-1.5">
                        <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Daftar Keyframe</label>
                        <div className="flex flex-col gap-1 max-h-32 overflow-y-auto">
                          {keyframes.slice().sort((a, b) => a.time - b.time).map((kf) => (
                            <button
                              key={kf.id}
                              onClick={() => handleSelectKeyframe(kf.id)}
                              className={`flex items-center justify-between px-2.5 py-1.5 rounded-md text-[10px] font-bold border transition-colors ${
                                selectedKfId === kf.id
                                  ? 'bg-accent-gold/20 border-accent-gold text-accent-gold'
                                  : 'bg-gray-50 dark:bg-surface-secondary border-gray-200 dark:border-border-primary text-gray-500 dark:text-text-muted hover:text-gray-900 dark:hover:text-text-primary'
                              }`}
                            >
                              <span>{kf.time.toFixed(1)}s</span>
                              <span className="opacity-70 font-mono">zoom {kf.zoom.toFixed(1)}x</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {selectedKf && (
                      <div className="space-y-3 bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-3">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-bold text-accent-gold uppercase tracking-wider font-display">Keyframe {selectedKf.time.toFixed(1)}s</span>
                          <button
                            onClick={handleDeleteSelectedKeyframe}
                            className="p-1 rounded hover:bg-accent-teal/20 text-accent-teal transition-colors"
                            title="Hapus keyframe ini"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>

                        <div className="space-y-1.5">
                          <div className="flex justify-between items-center">
                            <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Posisi X</label>
                            <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{(selectedKf.x * 100).toFixed(0)}%</span>
                          </div>
                          <input
                            type="range" min="0" max="1" step="0.01"
                            value={selectedKf.x}
                            onChange={(e) => addOrUpdateKeyframeAtCurrentTime({ x: Number(e.target.value) })}
                            className="w-full accent-accent-gold"
                          />
                        </div>

                        <div className="space-y-1.5">
                          <div className="flex justify-between items-center">
                            <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Posisi Y</label>
                            <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{(selectedKf.y * 100).toFixed(0)}%</span>
                          </div>
                          <input
                            type="range" min="0" max="1" step="0.01"
                            value={selectedKf.y}
                            onChange={(e) => addOrUpdateKeyframeAtCurrentTime({ y: Number(e.target.value) })}
                            className="w-full accent-accent-gold"
                          />
                        </div>

                        <div className="space-y-1.5">
                          <div className="flex justify-between items-center">
                            <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Zoom</label>
                            <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{selectedKf.zoom.toFixed(2)}x</span>
                          </div>
                          <input
                            type="range" min="1" max="6" step="0.05"
                            value={selectedKf.zoom}
                            onChange={(e) => addOrUpdateKeyframeAtCurrentTime({ zoom: Number(e.target.value) })}
                            className="w-full accent-accent-gold"
                          />
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {activeTab === 'subtitles' && (
              <div className="space-y-4 animate-in fade-in slide-in-from-right-2 duration-300">
                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">SRT Editor</label>
                  <textarea
                    value={srtContent}
                    onChange={(e) => setSrtContent(e.target.value)}
                    className="w-full h-32 bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-2.5 text-[10px] font-mono text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors resize-none"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Visual Style</label>
                  <select
                    value={subtitleStyle}
                    onChange={(e) => setSubtitleStyle(e.target.value)}
                    className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors"
                  >
                    <option value="hormozi">Hormozi (Bold, Outline)</option>
                    <option value="minimalis">Minimalis (White)</option>
                    <option value="yellow_box">Yellow Box</option>
                  </select>
                </div>

                 <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Mode Kemunculan</label>
                  <select
                    value={captionMode}
                    onChange={(e) => {
                      const newMode = e.target.value;
                      setCaptionMode(newMode);
                      if (newMode === 'word_by_word') setSrtContent(srtWordData);
                      else if (newMode === 'two_words') setSrtContent(srtTwoWordsData);
                      else setSrtContent(srtSentenceData);
                    }}
                    className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors"
                  >
                    <option value="sentence">Per Kalimat (Klasik)</option>
                    <option value="word_by_word">Per Kata (Viral / Hormozi)</option>
                    <option value="two_words">Per Dua Kata (Balance)</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Animasi Teks</label>
                  <select
                    value={animationStyle}
                    onChange={(e) => setAnimationStyle(e.target.value)}
                    className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors"
                  >
                    <option value="static">Tanpa Animasi</option>
                    <option value="pop">Pop-up & Bounce (Hormozi Style)</option>
                    <option value="fade">Fade-in & Smooth</option>
                    <option value="typewriter">Efek Ketik (Tipe Mesin Tik)</option>
                  </select>
                </div>

                <div className="space-y-1.5 flex items-center justify-between">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Warna Subtitle</label>
                  <input
                    type="color"
                    value={subColor}
                    onChange={(e) => setSubColor(e.target.value)}
                    className="w-8 h-8 rounded border border-gray-200 dark:border-border-primary cursor-pointer p-0.5 bg-gray-50 dark:bg-surface-secondary"
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Ukuran Subtitle</label>
                    <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{subSize}</span>
                  </div>
                  <input
                    type="range"
                    min="20" max="120" step="1"
                    value={subSize}
                    onChange={(e) => setSubSize(Number(e.target.value))}
                    className="w-full accent-accent-gold"
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Posisi Y Subtitle</label>
                    <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{subMarginV}</span>
                  </div>
                  <input
                    type="range"
                    min="0" max="1920" step="10"
                    value={subMarginV}
                    onChange={(e) => setSubMarginV(Number(e.target.value))}
                    className="w-full accent-accent-gold"
                  />
                </div>
              </div>
            )}

            {activeTab === 'watermark' && (
              <div className="space-y-4 animate-in fade-in slide-in-from-right-2 duration-300">
                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Watermark / Tag</label>
                  <input
                    type="text"
                    value={watermark}
                    onChange={(e) => setWatermark(e.target.value)}
                    placeholder="@channel"
                    maxLength={20}
                    className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors"
                  />
                </div>

                <div className="space-y-1.5 flex items-center justify-between">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Warna Text</label>
                  <input
                    type="color"
                    value={wmColor}
                    onChange={(e) => setWmColor(e.target.value)}
                    className="w-8 h-8 rounded border border-gray-200 dark:border-border-primary cursor-pointer p-0.5 bg-gray-50 dark:bg-surface-secondary"
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Ukuran Text</label>
                    <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{wmSize}</span>
                  </div>
                  <input
                    type="range"
                    min="10" max="100" step="1"
                    value={wmSize}
                    onChange={(e) => setWmSize(Number(e.target.value))}
                    className="w-full accent-accent-gold"
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Posisi X</label>
                    <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{wmX}</span>
                  </div>
                  <input
                    type="range"
                    min="0" max="1080" step="10"
                    value={wmX}
                    onChange={(e) => setWmX(Number(e.target.value))}
                    className="w-full accent-accent-gold"
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider">Posisi Y</label>
                    <span className="text-[10px] text-gray-500 dark:text-text-muted font-mono">{wmY}</span>
                  </div>
                  <input
                    type="range"
                    min="0" max="1920" step="10"
                    value={wmY}
                    onChange={(e) => setWmY(Number(e.target.value))}
                    className="w-full accent-accent-gold"
                  />
                </div>
              </div>
            )}

            {activeTab === 'social' && (
              <div className="space-y-4 animate-in fade-in slide-in-from-right-2 duration-300">
                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold text-gray-500 dark:text-text-muted block uppercase tracking-wider">Generated Caption</label>
                  <textarea
                    value={socialCaption}
                    onChange={(e) => setSocialCaption(e.target.value)}
                    className="w-full h-32 bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-2.5 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold transition-colors resize-none"
                  />
                </div>
                <button
                  onClick={handleCopy}
                  className="w-full bg-gray-100 dark:bg-surface-secondary hover:bg-gray-200 dark:hover:opacity-90 text-gray-700 dark:text-text-primary font-bold py-2 px-3 rounded-lg transition-colors text-xs border border-gray-200 dark:border-border-primary"
                >
                  {copied ? 'Tersalin!' : 'Copy'}
                </button>
              </div>
            )}
          </div>

          <div className="p-3 border-t border-gray-200/50 dark:border-border-primary bg-white dark:bg-surface-primary transition-colors flex flex-col gap-2">
            {error && <p className="text-accent-teal text-[10px] font-bold text-center">{error}</p>}
            <div className="flex flex-col items-center gap-1">
              <button
                onClick={handleApply}
                disabled={saving || status === 'processing'}
                className="w-full bg-accent-gold hover:opacity-90 text-gray-900 disabled:bg-gray-100 dark:disabled:bg-surface-secondary disabled:text-gray-400 dark:disabled:text-text-muted font-bold py-2 px-3 rounded-lg flex items-center justify-center gap-1.5 transition-all text-xs disabled:opacity-50 disabled:pointer-events-none"
              >
                {saving || status === 'processing' ? (
                  <><Loader2 className="w-3.5 h-3.5 animate-spin text-gray-900" /> Merender... {status === 'processing' ? `${progress}%` : ''}</>
                ) : (
                  <><Save className="w-3.5 h-3.5 text-gray-900" /> Terapkan & Simpan</>
                )}
              </button>
              {showSuccess && (
                <span className="text-[10px] font-bold text-accent-gold animate-in fade-in slide-in-from-top-1">Perubahan berhasil disimpan!</span>
              )}
            </div>

            <a
              href="#"
              onClick={handleDownload}
              className="w-full bg-white dark:bg-surface-secondary text-accent-gold hover:opacity-90 border border-gray-200 dark:border-border-primary font-bold py-2 px-3 rounded-lg flex items-center justify-center gap-1.5 transition-all text-xs shadow-sm"
            >
              <Download className="w-3.5 h-3.5" /> Simpan Klip ke PC
            </a>
          </div>
        </div>

        {/* Right Side: Preview & Timeline */}
        <div className="flex-1 bg-gray-50 dark:bg-surface-secondary relative flex flex-col p-4 overflow-hidden transition-colors">
          <div className="absolute top-6 right-6 z-20 flex flex-col gap-2">
            <button
              onClick={() => setShowSafeZones(!showSafeZones)}
              className={`p-2 rounded-lg shadow-sm border transition-all ${
                showSafeZones ? 'bg-accent-gold border-accent-gold text-gray-900' : 'bg-white dark:bg-surface-primary border-gray-200 dark:border-border-primary text-gray-500 dark:text-text-muted hover:text-accent-gold'
              }`}
              title="Safe Zones"
            >
              <Maximize2 className="w-4 h-4" />
            </button>
          </div>

          <div className="flex-1 relative flex items-center justify-center min-h-[400px]">
            <div
              ref={previewContainerRef}
              className="relative h-full max-h-[60vh] aspect-[9/16] bg-black rounded-xl shadow-2xl overflow-hidden ring-1 ring-gray-200 dark:ring-border-primary"
              style={{ containerType: 'inline-size' }}
            >
              <video
                ref={videoRef}
                src={clip.raw_url || clip.url}
                className={`w-full h-full transition-all ${isCropEditing ? 'object-contain' : 'object-cover'}`}
                controls={!isCropEditing}
                loop
                autoPlay
                onLoadedMetadata={(e) => {
                  const v = e.currentTarget;
                  setVideoNatural({ w: v.videoWidth, h: v.videoHeight });
                  setVideoDuration(v.duration || 0);
                }}
                onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
              />

              {/* Click area siluman untuk play/pause (dimatikan saat lagi drag crop box) */}
              {!isCropEditing && (
                <div
                  className="absolute inset-x-0 top-0 bottom-14 z-20 cursor-pointer"
                  onClick={(e) => {
                    const vid = e.currentTarget.parentElement?.querySelector('video');
                    if (vid) vid.paused ? vid.play() : vid.pause();
                  }}
                />
              )}

              {/* Overlay kotak crop manual: hanya tampil saat tab Crop + mode Manual aktif */}
              {isCropEditing && videoNatural.w > 0 && previewContainerRef.current && (() => {
                const rect = previewContainerRef.current!.getBoundingClientRect();
                const contain = getContainRect(rect.width, rect.height, videoNatural.w, videoNatural.h);
                const targetRatio = 1080 / 1920;
                let cropWFrac: number, cropHFrac: number;
                if (videoNatural.w / videoNatural.h > targetRatio) {
                  cropHFrac = 1;
                  cropWFrac = targetRatio / (videoNatural.w / videoNatural.h);
                } else {
                  cropWFrac = 1;
                  cropHFrac = (videoNatural.w / videoNatural.h) / targetRatio;
                }
                const boxW = (cropWFrac / displayedCrop.zoom) * contain.width;
                const boxH = (cropHFrac / displayedCrop.zoom) * contain.height;
                const centerXpx = displayedCrop.x * contain.width;
                const centerYpx = displayedCrop.y * contain.height;
                const boxLeft = clamp(centerXpx - boxW / 2, 0, Math.max(0, contain.width - boxW)) + contain.left;
                const boxTop = clamp(centerYpx - boxH / 2, 0, Math.max(0, contain.height - boxH)) + contain.top;

                return (
                  <div className="absolute inset-0 z-30 pointer-events-none">
                    {/* Mask gelap di luar area crop */}
                    <div className="absolute inset-0 bg-black/60" style={{
                      clipPath: `polygon(0% 0%, 0% 100%, ${boxLeft}px 100%, ${boxLeft}px ${boxTop}px, ${boxLeft + boxW}px ${boxTop}px, ${boxLeft + boxW}px ${boxTop + boxH}px, ${boxLeft}px ${boxTop + boxH}px, ${boxLeft}px 100%, 100% 100%, 100% 0%)`
                    }} />
                    {/* Kotak crop, draggable */}
                    <div
                      className="absolute border-2 border-accent-gold shadow-[0_0_0_9999px_rgba(0,0,0,0)] pointer-events-auto cursor-move"
                      style={{ left: boxLeft, top: boxTop, width: boxW, height: boxH }}
                      onPointerDown={(e) => handleBoxPointerDown(e, 'move')}
                    >
                      <div className="absolute inset-0 border border-white/30 m-[8.33%]" />
                      <div
                        className="absolute -right-2 -bottom-2 w-4 h-4 bg-accent-gold rounded-full border-2 border-white shadow-md cursor-nwse-resize pointer-events-auto"
                        onPointerDown={(e) => handleBoxPointerDown(e, 'resize')}
                        title="Tarik untuk zoom"
                      />
                    </div>
                  </div>
                );
              })()}

              {activeSub && (
                <div className="absolute inset-x-0 pointer-events-none z-10 flex flex-col items-center justify-end drop-shadow-md"
                  style={{ bottom: `${(subMarginV / 1920) * 100}%`, fontSize: `${(subSize / 1080) * 100}cqw` }}>
                  {renderAnimatedSubtitle()}
                </div>
              )}

              {watermark && (
                <div
                  className="absolute pointer-events-none z-10 font-bold whitespace-pre drop-shadow-md"
                  style={{
                    color: wmColor,
                    left: `${(wmX / 1080) * 100}%`,
                    top: `${(wmY / 1920) * 100}%`,
                    fontSize: `${(wmSize / 1080) * 100}cqw`,
                  }}
                >
                  {watermark}
                </div>
              )}

              {showSafeZones && (
                <div className="absolute inset-0 pointer-events-none z-10 border border-accent-teal/30">
                  <div className="absolute right-0 bottom-[15%] w-12 h-1/2 bg-accent-teal/15 border-l border-accent-teal/40 flex items-center justify-center">
                    <span className="text-[6px] text-white font-bold -rotate-90 opacity-80 tracking-widest font-mono">UI</span>
                  </div>
                  <div className="absolute bottom-0 left-0 right-0 h-[20%] bg-accent-teal/15 border-t border-accent-teal/40 flex items-center justify-center">
                    <span className="text-[6px] text-white font-bold opacity-80 tracking-widest font-mono">CAPTION</span>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Timeline: scrubber + (kalau mode manual) jalur keyframe */}
          <div className="w-full h-24 bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary rounded-xl mt-4 flex flex-col overflow-hidden shadow-inner shrink-0">
            <div className="h-8 bg-gray-50 dark:bg-surface-secondary border-b border-gray-200/50 dark:border-border-primary flex items-center justify-between px-4">
              <span className="text-[10px] font-bold text-gray-500 dark:text-text-muted uppercase tracking-wider font-display">
                {visualMode === 'manual' ? 'Timeline Keyframe' : 'Timeline'}
              </span>
              <span className="text-[10px] font-mono text-gray-500 dark:text-text-muted">
                {currentTime.toFixed(1)}s / {videoDuration.toFixed(1)}s
              </span>
            </div>
            <div
              ref={timelineTrackRef}
              onPointerDown={handleTimelinePointerDown}
              className="flex-1 relative bg-gray-50/50 dark:bg-surface-secondary/50 cursor-pointer select-none"
              style={{ backgroundImage: 'linear-gradient(90deg, rgba(128,128,128,0.15) 1px, transparent 1px)', backgroundSize: '40px 100%' }}
            >
              {/* Playhead, fungsional sesuai currentTime video */}
              <div
                className="absolute top-0 bottom-0 w-px bg-accent-teal shadow-sm z-10 pointer-events-none"
                style={{ left: videoDuration > 0 ? `${(currentTime / videoDuration) * 100}%` : '0%' }}
              >
                <div className="w-3 h-3 bg-accent-teal rounded-full absolute -top-1.5 -translate-x-1/2 shadow-md" />
              </div>

              {/* Marker keyframe (diamond), cuma muncul di mode manual */}
              {visualMode === 'manual' && videoDuration > 0 && keyframes.map((kf) => (
                <div
                  key={kf.id}
                  onPointerDown={(e) => handleKeyframeMarkerPointerDown(e, kf.id)}
                  className={`absolute top-1/2 w-3 h-3 -translate-x-1/2 -translate-y-1/2 rotate-45 cursor-ew-resize border-2 z-20 ${
                    selectedKfId === kf.id
                      ? 'bg-accent-gold border-white shadow-sm'
                      : 'bg-gray-400 dark:bg-surface-secondary border-gray-200 dark:border-border-primary shadow-sm'
                  }`}
                  style={{ left: `${(kf.time / videoDuration) * 100}%` }}
                  title={`${kf.time.toFixed(1)}s`}
                />
              ))}
            </div>
          </div>

        </div>

      </div>
    </div>
  );
}

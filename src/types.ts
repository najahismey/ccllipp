export interface VideoData {
  title: string;
  duration: number;
  download_url: string;
  youtubeUrl?: string;
}

export interface TrimConfig {
  clipCount: number;
  durationPerClip: number;
}

export interface AISegment {
  start: number;
  end: number;
  title: string;
  caption: string;
  viral_score?: number;
}

export interface ClipResult {
  url: string;
  title: string;
  caption: string;
  raw_url?: string;
  srtContent?: string;
  srtSentence?: string;
  srtWord?: string;
  srtTwoWords?: string;
  srtAss?: string;
  viralScore?: number;
}

export interface VisualKeyframe {
  time: number;   // detik, posisi keyframe di timeline klip
  x: number;      // 0..1, titik tengah crop secara horizontal (relatif ke frame video sumber)
  y: number;      // 0..1, titik tengah crop secara vertikal (relatif ke frame video sumber)
  zoom: number;   // >= 1.0, makin besar makin zoom-in
}

export interface ClipSettings {
  visual: {
    layoutType: string;
    mode?: 'auto' | 'manual';
    zoom: number;
    pan: number;
    panTop?: number;
    panBottom?: number;
    keyframes?: VisualKeyframe[];
  };
  teks: {
    autoSubtitle: boolean;
    textStyle: string;
    caption_style?: string;
    animationStyle?: string;
    watermark: string;
    srtContent?: string;
    subColor?: string;
    subSize?: number;
    subMarginV?: number;
    wmColor?: string;
    wmX?: number;
    wmY?: number;
    wmSize?: number;
  };
}

export interface ProjectData {
  id?: string;
  name: string;
  updatedAt: string;
  videoData: VideoData;
  clips: ClipResult[];
}

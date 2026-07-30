import { useState, useEffect } from 'react';

export type JobStatus = 'pending' | 'processing' | 'done' | 'failed';

interface JobState {
  status: JobStatus;
  progress: number;
  resultUrl: string | null;
  srtContent: string | null;
  srtSentence?: string | null;
  srtWord?: string | null;
  srtTwoWords?: string | null;
  srtAss?: string | null;
  error: string | null;
}

export function useAsyncJob(jobId: string | null) {
  const [jobState, setJobState] = useState<JobState>({
    status: 'pending',
    progress: 0,
    resultUrl: null,
    srtContent: null,
    srtSentence: null,
    srtWord: null,
    srtTwoWords: null,
    srtAss: null,
    error: null,
  });

  useEffect(() => {
    if (!jobId) {
      setJobState({
        status: 'pending',
        progress: 0,
        resultUrl: null,
        srtContent: null,
        srtSentence: null,
        srtWord: null,
        srtTwoWords: null,
        srtAss: null,
        error: null,
      });
      return;
    }

    const interval = setInterval(async () => {
      try {
        const response = await fetch(`/api/job-status/${jobId}`);
        if (!response.ok) {
          throw new Error('Gagal memeriksa status job');
        }
        
        const data = await response.json();
        
        setJobState({
          status: data.status || 'pending',
          progress: data.progress || 0,
          resultUrl: data.result_url || data.resultUrl || null,
          srtContent: data.srt_content || data.srtContent || null,
          srtSentence: data.srt_sentence || data.srtSentence || null,
          srtWord: data.srt_word || data.srtWord || null,
          srtTwoWords: data.srt_two_words || data.srtTwoWords || null,
          srtAss: data.srt_ass || data.srtAss || null,
          error: data.error || null,
        });

        if (data.status === 'done' || data.status === 'failed') {
          clearInterval(interval);
        }
      } catch (err: any) {
        setJobState(prev => ({
          ...prev,
          status: 'failed',
          error: err.message || 'Terjadi kesalahan saat memeriksa status',
        }));
        clearInterval(interval);
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [jobId]);

  return jobState;
}

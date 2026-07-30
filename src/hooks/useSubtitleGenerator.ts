import { useState, useCallback } from 'react';

export function useSubtitleGenerator() {
    const [isModelLoading, setIsModelLoading] = useState(false);
    const [isModelReady, setIsModelReady] = useState(true);
    const [isTranscribing, setIsTranscribing] = useState(false);
    const [progress, setProgress] = useState(0);
    const [srtContent, setSrtContent] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    
    const initModel = useCallback(() => {
        // Backend Python handles the model, so we just set ready
        setIsModelReady(true);
    }, []);

    const generateSubtitle = useCallback(async (audioUrl: string): Promise<string> => {
        setIsTranscribing(true);
        setError(null);
        setSrtContent(null);
        setProgress(0);
        
        try {
            console.log('Fetching media from URL:', audioUrl);
            const response = await fetch(audioUrl);
            const blob = await response.blob();
            
            const formData = new FormData();
            formData.append('audio', blob, 'video.mp4');
            
            console.log('Sending to Python backend for transcription...');
            
            const backendResponse = await fetch('/api/transcribe', {
                method: 'POST',
                body: formData
            });
            
            if (!backendResponse.ok) {
                const errText = await backendResponse.text();
                throw new Error(`Backend error: ${backendResponse.status} ${errText}`);
            }
            
            const srtText = await backendResponse.text();
            setSrtContent(srtText);
            setIsTranscribing(false);
            setProgress(100);
            
            console.log('Transcription complete!');
            return srtText;
        } catch (err: any) {
            console.error('Failed to process audio via backend:', err);
            setError(err.message || 'Failed to process audio');
            setIsTranscribing(false);
            throw err;
        }
    }, []);

    return {
        isModelLoading,
        isModelReady,
        isTranscribing,
        progress,
        srtContent,
        error,
        initModel,
        generateSubtitle
    };
}

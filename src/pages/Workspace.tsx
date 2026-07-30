import { useState } from 'react';
import TopBar from '../components/TopBar';
import MinimalistInput from '../components/MinimalistInput';
import ConfigPanel from '../components/ConfigPanel';
import ResultGallery from '../components/ResultGallery';
import ProEditor from '../components/ProEditor';
import ProjectsModal from '../components/ProjectsModal';
import ApiKeyModal from '../components/ApiKeyModal';
import { VideoData, ClipResult, ProjectData } from '../types';

export default function Workspace() {
  const [videoData, setVideoData] = useState<VideoData | null>(null);
  const [clips, setClips] = useState<ClipResult[]>([]);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<'save' | 'load'>('save');
  const [currentProjectId, setCurrentProjectId] = useState<string | null>(null);

  const [apiKey, setApiKey] = useState(localStorage.getItem('geminiApiKey') || '');
  const [showApiModal, setShowApiModal] = useState(false);
  const [isSmartMode, setIsSmartMode] = useState(!!localStorage.getItem('geminiApiKey'));

  const handleSaveApiKey = (key: string) => {
    localStorage.setItem('geminiApiKey', key);
    setApiKey(key);
    setShowApiModal(false);
    setIsSmartMode(true);
  };

  const handleUpdateClip = (index: number, newClip: ClipResult) => {
    setClips(prev => {
      const updated = [...prev];
      updated[index] = newClip;
      return updated;
    });
  };

  const handleSaveProject = async (name: string) => {
    if (!videoData) return;
    
    try {
      const payload: ProjectData = {
        name,
        updatedAt: new Date().toISOString(),
        videoData,
        clips
      };
      
      if (currentProjectId) {
        payload.id = currentProjectId;
      }
      
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      
      if (res.ok) {
        const data = await res.json();
        setCurrentProjectId(data.id);
        setIsModalOpen(false);
      } else {
        alert('Gagal menyimpan project');
      }
    } catch (err) {
      console.error(err);
      alert('Terjadi kesalahan saat menyimpan project');
    }
  };

  const handleLoadProject = (project: ProjectData) => {
    setVideoData(project.videoData);
    setClips(project.clips || []);
    setCurrentProjectId(project.id || null);
    setIsModalOpen(false);
  };

  const openSaveModal = () => {
    if (!videoData) {
      alert('Tidak ada data video untuk disimpan. Harap load video terlebih dahulu.');
      return;
    }
    setModalMode('save');
    setIsModalOpen(true);
  };

  const openLoadModal = () => {
    setModalMode('load');
    setIsModalOpen(true);
  };

  const handleNewProject = () => {
    setVideoData(null);
    setClips([]);
    setEditingIndex(null);
    setCurrentProjectId(null);
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-bg-primary flex flex-col font-sans overflow-x-hidden transition-colors">
      <TopBar 
        onOpenSaveModal={openSaveModal} 
        onOpenLoadModal={openLoadModal} 
        onNewProject={handleNewProject}
        apiKey={apiKey}
        onOpenApiModal={() => setShowApiModal(true)}
        isSmartMode={isSmartMode}
        setIsSmartMode={setIsSmartMode}
      />
      
      <main className="flex-1 w-full max-w-5xl mx-auto py-6 px-4">
        <MinimalistInput onVideoLoaded={setVideoData} />

        {videoData && (
          <div className="mt-8">
            <ConfigPanel 
              videoData={videoData} 
              onClipsGenerated={setClips} 
              isSmartMode={isSmartMode}
            />
          </div>
        )}

        {clips.length > 0 && (
          <div className="mt-8">
            <ResultGallery 
              clips={clips} 
              onEditClip={setEditingIndex}
              onReset={() => {
                setClips([]);
                setVideoData(null);
                setEditingIndex(null);
                setCurrentProjectId(null);
              }}
            />
          </div>
        )}

        {editingIndex !== null && (
          <div key={editingIndex} className="mt-8">
            <ProEditor 
              clip={clips[editingIndex]} 
              onClose={() => setEditingIndex(null)}
              onSave={(newClip) => handleUpdateClip(editingIndex, newClip)}
            />
          </div>
        )}
      </main>

      <ProjectsModal 
        isOpen={isModalOpen}
        mode={modalMode}
        onClose={() => setIsModalOpen(false)}
        onSave={handleSaveProject}
        onLoad={handleLoadProject}
      />
      
      <ApiKeyModal
        isOpen={showApiModal}
        onClose={() => setShowApiModal(false)}
        onSave={handleSaveApiKey}
        initialKey={apiKey}
      />
    </div>
  );
}

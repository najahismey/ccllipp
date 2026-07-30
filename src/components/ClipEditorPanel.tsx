import React, { useState, useEffect } from 'react';
import { SlidersHorizontal, Type, Wand2 } from 'lucide-react';

interface ClipEditorPanelProps {
  clipId: string | number;
  onApply: (settings: any) => void;
  onPreviewChange?: (settings: any) => void;
}

export default function ClipEditorPanel({ clipId, onApply, onPreviewChange }: ClipEditorPanelProps) {
  const [activeTab, setActiveTab] = useState<'visual' | 'teks'>('visual');
  
  // Visual states
  const [layoutType, setLayoutType] = useState('auto');
  const [zoom, setZoom] = useState(1.0);
  const [pan, setPan] = useState(0);
  const [panTop, setPanTop] = useState(0);
  const [panBottom, setPanBottom] = useState(0);

  // Teks states
  const [autoSubtitle, setAutoSubtitle] = useState(false);
  const [textStyle, setTextStyle] = useState('hormozi');
  const [watermark, setWatermark] = useState('');

  useEffect(() => {
    if (onPreviewChange) {
      onPreviewChange({
        layoutType,
        zoom,
        ...(layoutType === 'split' ? { panTop, panBottom } : { pan })
      });
    }
  }, [layoutType, zoom, pan, panTop, panBottom, onPreviewChange]);

  const handleApply = () => {
    const settings = {
      clipId,
      visual: {
        layoutType,
        zoom,
        ...(layoutType === 'split' ? { panTop, panBottom } : { pan })
      },
      teks: {
        autoSubtitle,
        textStyle: autoSubtitle ? textStyle : null,
        watermark
      }
    };
    console.log('Terapkan Editan & Render:', settings);
    onApply(settings);
  };

  return (
    <div className="mt-3 pt-3 border-t border-gray-100 flex flex-col gap-3 animate-in fade-in slide-in-from-top-2 duration-200">
      {/* Menu Tab */}
      <div className="flex gap-1.5 p-1 bg-gray-100/80 rounded-lg">
        <button
          onClick={() => setActiveTab('visual')}
          className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 text-[11px] font-semibold rounded-md transition-all ${
            activeTab === 'visual' ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
          }`}
        >
          <SlidersHorizontal className="w-3.5 h-3.5" />
          Visual
        </button>
        <button
          onClick={() => setActiveTab('teks')}
          className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 text-[11px] font-semibold rounded-md transition-all ${
            activeTab === 'teks' ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
          }`}
        >
          <Type className="w-3.5 h-3.5" />
          Teks
        </button>
      </div>

      {/* Tab Content */}
      <div className="flex-1 bg-gray-50/50 rounded-lg p-2.5 border border-gray-100">
        {activeTab === 'visual' && (
          <div className="flex flex-col gap-3.5">
            <div>
              <label className="block text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-1.5">Tipe Layout</label>
              <select
                value={layoutType}
                onChange={(e) => setLayoutType(e.target.value)}
                className="w-full text-[11px] font-medium border-gray-200 rounded-lg shadow-sm focus:border-indigo-500 focus:ring-indigo-500 bg-white py-1.5 px-2 outline-none border transition-colors"
              >
                <option value="auto">Otomatis (AI)</option>
                <option value="single">1 Wajah (Single)</option>
                <option value="split">2 Wajah (Split)</option>
              </select>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Zoom</label>
                <span className="text-[10px] font-bold text-indigo-600 bg-indigo-50 px-1.5 py-0.5 rounded">{zoom.toFixed(1)}x</span>
              </div>
              <input
                type="range"
                min="1.0"
                max="2.0"
                step="0.1"
                value={zoom}
                onChange={(e) => setZoom(parseFloat(e.target.value))}
                className="w-full accent-indigo-600 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer"
              />
            </div>

            {layoutType === 'split' ? (
              <>
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Kamera Atas</label>
                    <span className="text-[10px] font-bold text-gray-600">{panTop > 0 ? `+${panTop}` : panTop}</span>
                  </div>
                  <input
                    type="range"
                    min="-50"
                    max="50"
                    step="1"
                    value={panTop}
                    onChange={(e) => setPanTop(parseInt(e.target.value))}
                    className="w-full accent-indigo-600 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer"
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Kamera Bawah</label>
                    <span className="text-[10px] font-bold text-gray-600">{panBottom > 0 ? `+${panBottom}` : panBottom}</span>
                  </div>
                  <input
                    type="range"
                    min="-50"
                    max="50"
                    step="1"
                    value={panBottom}
                    onChange={(e) => setPanBottom(parseInt(e.target.value))}
                    className="w-full accent-indigo-600 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer"
                  />
                </div>
              </>
            ) : (
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Geser Posisi (Pan)</label>
                  <span className="text-[10px] font-bold text-gray-600">{pan > 0 ? `+${pan}` : pan}</span>
                </div>
                <input
                  type="range"
                  min="-50"
                  max="50"
                  step="1"
                  value={pan}
                  onChange={(e) => setPan(parseInt(e.target.value))}
                  className="w-full accent-indigo-600 h-1.5 bg-gray-200 rounded-lg appearance-none cursor-pointer"
                />
              </div>
            )}
          </div>
        )}

        {activeTab === 'teks' && (
          <div className="flex flex-col gap-3.5">
            <label className="flex items-center justify-between cursor-pointer p-2 bg-white rounded-lg border border-gray-200 shadow-sm hover:border-gray-300 transition-colors">
              <span className="text-[11px] font-semibold text-gray-700">Auto-Subtitle (ID)</span>
              <div className="relative inline-flex items-center">
                <input
                  type="checkbox"
                  className="sr-only peer"
                  checked={autoSubtitle}
                  onChange={(e) => setAutoSubtitle(e.target.checked)}
                />
                <div className="w-7 h-4 bg-gray-200 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-[100%] peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-3 after:w-3 after:transition-all peer-checked:bg-indigo-600"></div>
              </div>
            </label>

            <div className={`transition-opacity duration-200 ${autoSubtitle ? 'opacity-100' : 'opacity-50 pointer-events-none'}`}>
              <label className="block text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-1.5">Gaya Teks</label>
              <select
                value={textStyle}
                onChange={(e) => setTextStyle(e.target.value)}
                disabled={!autoSubtitle}
                className="w-full text-[11px] font-medium border-gray-200 rounded-lg shadow-sm focus:border-indigo-500 focus:ring-indigo-500 bg-white py-1.5 px-2 outline-none border transition-colors"
              >
                <option value="hormozi">Gaya Hormozi (Bold)</option>
                <option value="minimalis">Minimalis (Clean)</option>
                <option value="yellow_box">Kotak Kuning</option>
              </select>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Watermark</label>
                <span className="text-[9px] font-medium text-gray-400">{watermark.length}/20</span>
              </div>
              <input
                type="text"
                maxLength={20}
                placeholder="Misal: @nama_channel"
                value={watermark}
                onChange={(e) => setWatermark(e.target.value)}
                className="w-full text-[11px] font-medium border-gray-200 rounded-lg shadow-sm focus:border-indigo-500 focus:ring-indigo-500 bg-white py-1.5 px-2 outline-none border placeholder-gray-400 transition-colors"
              />
            </div>
          </div>
        )}
      </div>

      <button
        onClick={handleApply}
        className="w-full bg-gray-900 hover:bg-gray-800 text-white text-[11px] font-bold py-2 px-3 rounded-lg flex items-center justify-center gap-1.5 transition-colors shadow-sm"
      >
        <Wand2 className="w-3.5 h-3.5" />
        Terapkan Editan & Render
      </button>
    </div>
  );
}

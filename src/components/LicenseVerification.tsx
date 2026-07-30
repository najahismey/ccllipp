import { useState, useEffect } from 'react';
import { Key, ArrowRight, Loader2, Copy, ShieldAlert } from 'lucide-react';

export default function LicenseVerification({ onVerified }: { onVerified: () => void }) {
  const [key, setKey] = useState('');
  const [activationCode, setActivationCode] = useState('');
  const [hwid, setHwid] = useState('Mengambil ID...');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isManualMode, setIsManualMode] = useState(false);
  const [isCopied, setIsCopied] = useState(false);
  
  // Ambil HWID dari Python saat layar ini dimunculkan
  useEffect(() => {
    fetch('/api/get-hwid')
      .then(res => res.json())
      .then(data => {
        if (data.hardware_id) setHwid(data.hardware_id);
      })
      .catch(() => setHwid('Gagal mengambil HWID'));
  }, []);

  const copyToClipboard = () => {
    navigator.clipboard.writeText(hwid);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };
  
  const handleVerify = async () => {
    if (!key.trim()) return;
    setIsLoading(true);
    setError('');

    try {
      const response = await fetch('/api/verify-license', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ license_key: key.trim() })
      });
      
      let errorMessage = 'Lisensi tidak valid atau ditolak server.';
      try {
        const data = await response.json();
        if (data && data.error) {
          errorMessage = data.error;
        }
      } catch (jsonErr) {}

      if (response.ok) {
        localStorage.setItem('license_key', key.trim());
        onVerified();
      } else {
        setError(errorMessage);
      }
    } catch (e) {
      setError('Koneksi terputus. Server memblokir permintaan atau internet mati.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleManualVerify = async () => {
    if (!key.trim() || !activationCode.trim()) return;
    setIsLoading(true);
    setError('');

    try {
      const response = await fetch('/api/verify-license-manual', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          license_key: key.trim(),
          activation_code: activationCode.trim() 
        })
      });
      
      let errorMessage = 'Kode aktivasi tidak valid.';
      try {
        const data = await response.json();
        if (data && data.error) {
          errorMessage = data.error;
        }
      } catch (jsonErr) {}

      if (response.ok) {
        localStorage.setItem('license_key', key.trim());
        onVerified();
      } else {
        setError(errorMessage);
      }
    } catch (e) {
      setError('Terjadi kesalahan pada sistem lokal.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-bg-primary transition-colors px-4">
      <div className="w-full max-w-sm bg-white dark:bg-surface-primary border border-gray-200/50 dark:border-border-primary p-6 rounded-xl shadow-xl flex flex-col items-center">
        <div className="w-10 h-10 bg-accent-gold rounded-lg flex items-center justify-center text-gray-900 mb-4 shadow-sm">
          {isManualMode ? <ShieldAlert className="w-5 h-5" /> : <Key className="w-5 h-5" />}
        </div>
        <h2 className="text-sm font-bold text-gray-900 dark:text-text-primary mb-1 font-display">
          {isManualMode ? 'Aktivasi Manual' : 'Aktivasi Lisensi'}
        </h2>
        <p className="text-[10px] text-gray-500 dark:text-text-muted mb-6 text-center">
          {isManualMode 
            ? 'Gunakan mode ini jika aktivasi otomatis selalu gagal.' 
            : 'Masukkan kunci lisensi Anda untuk melanjutkan.'}
        </p>
        
        {isManualMode && (
          <div className="w-full mb-4 bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg p-3 text-left">
            <p className="text-[10px] text-gray-700 dark:text-text-primary mb-1 font-bold">1. Hardware ID Anda:</p>
            <div className="flex items-center gap-2 mb-3">
              <code className="flex-1 text-xs font-mono text-gray-900 dark:text-accent-gold bg-gray-200/50 dark:bg-bg-primary px-2 py-1.5 rounded truncate">
                {hwid}
              </code>
              <button 
                onClick={copyToClipboard} 
                className="p-1.5 bg-gray-200 dark:bg-surface-tertiary rounded hover:bg-gray-300 transition-colors flex-shrink-0" 
                title="Copy HWID"
              >
                {isCopied ? <span className="text-[10px] font-bold px-1 text-accent-teal">Copied!</span> : <Copy className="w-3.5 h-3.5 text-gray-700 dark:text-text-primary" />}
              </button>
            </div>
            <p className="text-[10px] text-gray-500 dark:text-text-muted leading-relaxed">
              2. Kunjungi <a href="https://aifounder.id/api/aktivasi.php" target="_blank" rel="noreferrer" className="text-accent-teal hover:underline font-bold">aifounder.id/aktivasi</a> di browser, lalu masukkan HWID di atas untuk mendapatkan Kode Aktivasi.
            </p>
          </div>
        )}

        <div className="w-full relative">
          <input 
            type="text" 
            value={key}
            onChange={(e) => setKey(e.target.value)}
            disabled={isLoading}
            placeholder="License Key (XXXX-XXXX-...)"
            className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold mb-3 transition-colors font-mono disabled:opacity-50"
            onKeyDown={(e) => { 
              if (e.key === 'Enter' && !isLoading) isManualMode ? handleManualVerify() : handleVerify(); 
            }}
          />
        </div>

        {isManualMode && (
          <div className="w-full relative">
            <input 
              type="text" 
              value={activationCode}
              onChange={(e) => setActivationCode(e.target.value)}
              disabled={isLoading}
              placeholder="Kode Aktivasi"
              className="w-full bg-gray-50 dark:bg-surface-secondary border border-gray-200 dark:border-border-primary rounded-lg px-3 py-2 text-xs font-medium text-gray-900 dark:text-text-primary focus:outline-none focus:border-accent-gold mb-3 transition-colors font-mono disabled:opacity-50"
              onKeyDown={(e) => { 
                if (e.key === 'Enter' && !isLoading) handleManualVerify(); 
              }}
            />
          </div>
        )}

        {error && (
          <p className="text-[10px] text-accent-teal font-bold mb-3 bg-red-50 dark:bg-accent-teal/10 px-2 py-1.5 rounded border border-red-100 dark:border-accent-teal/20 text-center w-full">
            {error}
          </p>
        )}

        <button 
          onClick={isManualMode ? handleManualVerify : handleVerify}
          disabled={isLoading || !key.trim() || (isManualMode && !activationCode.trim())}
          className="w-full bg-accent-gold text-gray-900 text-xs font-bold py-2.5 px-4 rounded-lg flex items-center justify-center gap-1.5 hover:opacity-90 transition-opacity shadow-sm disabled:opacity-50 disabled:cursor-not-allowed mb-4"
        >
          {isLoading ? (
            <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Memeriksa...</>
          ) : (
            <>{isManualMode ? 'Validasi Kode' : 'Aktivasi'} <ArrowRight className="w-3.5 h-3.5 text-gray-900" /></>
          )}
        </button>

        {/* Tombol Toggle Mode */}
        <button 
          onClick={() => {
            setIsManualMode(!isManualMode);
            setError('');
          }}
          className="text-[10px] text-gray-400 dark:text-text-muted hover:text-gray-700 dark:hover:text-text-primary transition-colors underline decoration-dotted underline-offset-2"
        >
          {isManualMode ? 'Kembali ke Aktivasi Otomatis' : 'Gagal Aktivasi? Gunakan Mode Manual'}
        </button>
      </div>
    </div>
  );
}
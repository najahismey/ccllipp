import { useState, useEffect } from 'react';
import Workspace from './pages/Workspace';
import LicenseVerification from './components/LicenseVerification';

export default function App() {
  const [isLicensed, setIsLicensed] = useState<boolean>(false);
  const [isChecking, setIsChecking] = useState<boolean>(true);

  useEffect(() => {
    // Theme setup
    const theme = localStorage.getItem('theme');
    if (theme === 'dark' || !theme) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }

    // License check
    const checkLicense = async () => {
      try {
        const response = await fetch('/api/check-license');
        if (response.status === 200) {
          setIsLicensed(true);
        } else {
          setIsLicensed(false);
          localStorage.removeItem('license_key');
        }
      } catch (err) {
        setIsLicensed(false);
        localStorage.removeItem('license_key');
      } finally {
        setIsChecking(false);
      }
    };

    checkLicense();
  }, []);

  if (isChecking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-bg-primary transition-colors">
        <div className="text-center animate-pulse">
          <p className="text-sm font-semibold text-gray-500 dark:text-text-muted">Memeriksa Lisensi...</p>
        </div>
      </div>
    );
  }

  return isLicensed ? <Workspace /> : <LicenseVerification onVerified={() => setIsLicensed(true)} />;
}

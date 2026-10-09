import { ConfigProvider } from 'antd';
import { BrowserRouter } from 'react-router-dom';
import { Portfolio } from '../features/portfolio/Portfolio';

export function App() {
  return <ConfigProvider theme={{ token: {
    colorPrimary: '#1a8917', colorText: '#242424', colorTextSecondary: '#6b6b6b',
    colorBgLayout: '#ffffff', colorBorderSecondary: '#ededed',
    fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, sans-serif',
    fontSize: 14, borderRadius: 6, controlHeight: 38,
  } }}><BrowserRouter><Portfolio /></BrowserRouter></ConfigProvider>;
}


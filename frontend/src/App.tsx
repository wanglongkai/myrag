import { DatabaseOutlined, MessageOutlined } from '@ant-design/icons';
import { Layout, Menu } from 'antd';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import KnowledgeBasesPage from './pages/KnowledgeBasesPage';
import KnowledgeBaseDetailPage from './pages/KnowledgeBaseDetailPage';
import ChatPage from './pages/ChatPage';

const { Content, Sider } = Layout;

export default function App() {
    const location = useLocation();
    const navigate = useNavigate();
    const selectedKey = location.pathname.startsWith('/chat') ? '/chat' : '/knowledge-bases';

    return (
        <Layout className="app-shell">
            <Sider width={224} className="app-sider" breakpoint="lg" collapsedWidth={64}>
                <div className="app-brand">
                    <span className="app-brand-mark">R</span>
                    <span className="app-brand-name">MyRAG</span>
                </div>
                <Menu
                    theme="dark"
                    mode="inline"
                    selectedKeys={[selectedKey]}
                    onClick={({ key }) => navigate(key)}
                    items={[
                        { key: '/knowledge-bases', icon: <DatabaseOutlined />, label: '知识库管理' },
                        { key: '/chat', icon: <MessageOutlined />, label: '智能问答' },
                    ]}
                />
                <div className="app-sider-footer">通用检索增强生成系统</div>
            </Sider>
            <Layout>
                <Content className="app-content">
                    <Routes>
                        <Route path="/" element={<Navigate to="/knowledge-bases" replace />} />
                        <Route path="/knowledge-bases" element={<KnowledgeBasesPage />} />
                        <Route path="/knowledge-bases/:id" element={<KnowledgeBaseDetailPage />} />
                        <Route path="/chat/:sessionId?" element={<ChatPage />} />
                        <Route path="*" element={<Navigate to="/knowledge-bases" replace />} />
                    </Routes>
                </Content>
            </Layout>
        </Layout>
    );
}

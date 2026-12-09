import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
    DeleteOutlined,
    EditOutlined,
    MessageOutlined,
    PlusOutlined,
    SendOutlined,
    StopOutlined,
} from '@ant-design/icons';
import {
    App,
    Button,
    Collapse,
    Input,
    InputNumber,
    Modal,
    Popconfirm,
    Select,
    Spin,
    Switch,
    Tooltip,
    Typography,
} from 'antd';
import { chatApi, knowledgeBaseApi, messageFromError, streamChat } from '../api';
import MarkdownContent from '../components/MarkdownContent';
import type {
    ChatMessage,
    ChatSession,
    ChatSessionDetail,
    Citation,
    KnowledgeBase,
} from '../types';

export default function ChatPage() {
    const { sessionId } = useParams();
    const navigate = useNavigate();
    const { message } = App.useApp();
    const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
    const [sessions, setSessions] = useState<ChatSession[]>([]);
    const [currentSession, setCurrentSession] = useState<ChatSessionDetail | null>(null);
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [selectedKbIds, setSelectedKbIds] = useState<string[]>([]);
    const [input, setInput] = useState('');
    const [topK, setTopK] = useState(5);
    const [candidateK, setCandidateK] = useState(20);
    const [threshold, setThreshold] = useState(0);
    const [useRerank, setUseRerank] = useState(true);
    const [loading, setLoading] = useState(false);
    const [streaming, setStreaming] = useState(false);
    const [renameOpen, setRenameOpen] = useState(false);
    const [renameValue, setRenameValue] = useState('');
    const abortRef = useRef<AbortController | null>(null);
    const skipLoadRef = useRef<string | null>(null);
    const bottomRef = useRef<HTMLDivElement | null>(null);

    const loadSessions = useCallback(async () => {
        try {
            setSessions(await chatApi.listSessions());
        } catch (error) {
            message.error(messageFromError(error));
        }
    }, [message]);

    useEffect(() => {
        const initialize = async () => {
            try {
                const [kbItems] = await Promise.all([knowledgeBaseApi.list(), loadSessions()]);
                setKnowledgeBases(kbItems);
            } catch (error) {
                message.error(messageFromError(error));
            }
        };
        void initialize();
        return () => abortRef.current?.abort();
    }, [loadSessions, message]);

    useEffect(() => {
        if (!sessionId) {
            setCurrentSession(null);
            setMessages([]);
            return;
        }
        if (skipLoadRef.current === sessionId) {
            skipLoadRef.current = null;
            return;
        }
        const load = async () => {
            setLoading(true);
            try {
                const detail = await chatApi.getSession(sessionId);
                setCurrentSession(detail);
                setMessages(detail.messages);
                setSelectedKbIds(detail.knowledge_base_ids);
            } catch (error) {
                message.error(messageFromError(error));
                navigate('/chat', { replace: true });
            } finally {
                setLoading(false);
            }
        };
        void load();
    }, [sessionId, message, navigate]);

    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: streaming ? 'auto' : 'smooth' });
    }, [messages, streaming]);

    const updateAssistant = (id: string, update: (item: ChatMessage) => ChatMessage) => {
        setMessages((items) => items.map((item) => (item.id === id ? update(item) : item)));
    };

    const send = async () => {
        const query = input.trim();
        if (!query || streaming) return;
        if (selectedKbIds.length === 0) {
            message.warning('请先选择至少一个知识库');
            return;
        }

        let activeSession = currentSession;
        try {
            if (!activeSession) {
                const created = await chatApi.createSession(selectedKbIds);
                activeSession = { ...created, messages: [] };
                setCurrentSession(activeSession);
                skipLoadRef.current = created.id;
                navigate(`/chat/${created.id}`, { replace: true });
            }
        } catch (error) {
            message.error(messageFromError(error));
            return;
        }

        const now = new Date().toISOString();
        const userId = `local-user-${Date.now()}`;
        const assistantId = `local-assistant-${Date.now()}`;
        const userMessage: ChatMessage = {
            id: userId,
            session_id: activeSession.id,
            role: 'user',
            content: query,
            citations: [],
            created_at: now,
        };
        const assistantMessage: ChatMessage = {
            id: assistantId,
            session_id: activeSession.id,
            role: 'assistant',
            content: '',
            citations: [],
            created_at: now,
        };
        setMessages((items) => [...items, userMessage, assistantMessage]);
        setInput('');
        setStreaming(true);
        const controller = new AbortController();
        abortRef.current = controller;

        try {
            await streamChat(
                activeSession.id,
                {
                    query,
                    knowledge_base_ids: selectedKbIds,
                    top_k: topK,
                    candidate_k: candidateK,
                    score_threshold: threshold,
                    use_rerank: useRerank,
                },
                {
                    onRetrieval: (result) => {
                        updateAssistant(assistantId, (item) => ({ ...item, citations: result.citations }));
                    },
                    onToken: (token) => {
                        updateAssistant(assistantId, (item) => ({ ...item, content: item.content + token }));
                    },
                    onDone: (messageId) => {
                        updateAssistant(assistantId, (item) => ({ ...item, id: messageId }));
                    },
                    onError: (detail) => {
                        updateAssistant(assistantId, (item) => ({
                            ...item,
                            content: item.content ? `${item.content}\n\n回答中断：${detail}` : `回答失败：${detail}`,
                        }));
                        message.error(detail);
                    },
                },
                controller.signal,
            );
        } catch (error) {
            if (error instanceof DOMException && error.name === 'AbortError') return;
            const detail = messageFromError(error);
            updateAssistant(assistantId, (item) => ({
                ...item,
                content: item.content || `回答失败：${detail}`,
            }));
            message.error(detail);
        } finally {
            abortRef.current = null;
            setStreaming(false);
            await loadSessions();
        }
    };

    const newChat = () => {
        if (streaming) return;
        setCurrentSession(null);
        setMessages([]);
        setInput('');
        navigate('/chat');
    };

    const removeSession = async (id: string) => {
        if (streaming) return;
        try {
            await chatApi.remove(id);
            message.success('会话已删除');
            if (id === sessionId) newChat();
            await loadSessions();
        } catch (error) {
            message.error(messageFromError(error));
        }
    };

    const renameSession = async () => {
        if (!currentSession || !renameValue.trim()) return;
        try {
            await chatApi.rename(currentSession.id, renameValue.trim());
            setCurrentSession({ ...currentSession, title: renameValue.trim() });
            setRenameOpen(false);
            message.success('会话已重命名');
            await loadSessions();
        } catch (error) {
            message.error(messageFromError(error));
        }
    };

    const citationPanel = (citations: Citation[]) => {
        if (citations.length === 0) return null;
        return (
            <div className="message-citations">
                <Collapse
                    ghost
                    size="small"
                    items={[
                        {
                            key: 'sources',
                            label: `查看 ${citations.length} 条引用来源`,
                            children: citations.map((citation, index) => (
                                <div className="citation-item" key={citation.vector_id}>
                                    <div className="citation-meta">
                                        <span>
                                            [{index + 1}] {citation.document_name} · 分块 {citation.chunk_index + 1}
                                        </span>
                                        <span>相关度 {citation.score.toFixed(3)}</span>
                                    </div>
                                    <div className="citation-content">{citation.content}</div>
                                </div>
                            )),
                        },
                    ]}
                />
            </div>
        );
    };

    return (
        <div className="chat-layout">
            <aside className="session-panel">
                <Button
                    type="primary"
                    block
                    icon={<PlusOutlined />}
                    className="session-new-button"
                    onClick={newChat}
                    disabled={streaming}
                >
                    新建会话
                </Button>
                <div className="session-list">
                    {sessions.map((session) => (
                        <div
                            className={`session-item ${session.id === sessionId ? 'active' : ''}`}
                            key={session.id}
                            onClick={() => !streaming && navigate(`/chat/${session.id}`)}
                        >
                            <span className="session-item-title" title={session.title}>
                                {session.title}
                            </span>
                            <Popconfirm title="删除该会话及全部消息？" onConfirm={() => removeSession(session.id)}>
                                <Button
                                    type="text"
                                    size="small"
                                    className="session-delete"
                                    icon={<DeleteOutlined />}
                                    onClick={(event) => event.stopPropagation()}
                                />
                            </Popconfirm>
                        </div>
                    ))}
                </div>
            </aside>
            <main className="chat-main">
                <div className="chat-toolbar">
                    <Select
                        mode="multiple"
                        className="chat-kb-select"
                        value={selectedKbIds}
                        onChange={setSelectedKbIds}
                        disabled={streaming}
                        placeholder="选择一个或多个知识库"
                        maxTagCount="responsive"
                        options={knowledgeBases.map((item) => ({ value: item.id, label: item.name }))}
                    />
                    <div className="chat-settings">
                        <span className="chat-setting-number">
                            Top K <InputNumber min={1} max={20} value={topK} onChange={(value) => setTopK(value ?? 5)} />
                        </span>
                        <span className="chat-setting-number">
                            候选
                            <InputNumber min={1} max={100} value={candidateK} onChange={(value) => setCandidateK(value ?? 20)} />
                        </span>
                        <span className="chat-setting-number">
                            阈值
                            <InputNumber min={-1} max={1} step={0.05} value={threshold} onChange={(value) => setThreshold(value ?? 0)} />
                        </span>
                        <Tooltip title="未配置 Rerank 服务时自动使用向量相似度排序">
                            <span>
                                Rerank <Switch size="small" checked={useRerank} onChange={setUseRerank} />
                            </span>
                        </Tooltip>
                        {currentSession && (
                            <Button
                                type="text"
                                icon={<EditOutlined />}
                                title="重命名会话"
                                onClick={() => {
                                    setRenameValue(currentSession.title);
                                    setRenameOpen(true);
                                }}
                            />
                        )}
                    </div>
                </div>
                <div className="chat-messages">
                    {loading ? (
                        <div className="chat-empty"><Spin /></div>
                    ) : messages.length === 0 ? (
                        <div className="chat-empty">
                            <div className="chat-empty-icon"><MessageOutlined /></div>
                            <Typography.Title level={4}>开始知识库问答</Typography.Title>
                            <Typography.Paragraph type="secondary">
                                选择知识库后输入问题，回答将附带来源引用
                            </Typography.Paragraph>
                        </div>
                    ) : (
                        messages.map((item) => (
                            <div className={`chat-message ${item.role}`} key={item.id}>
                                <div className="message-body">
                                    {item.role === 'assistant' && <div className="message-role">MyRAG 智能助手</div>}
                                    <div className="message-content">
                                        {item.role === 'assistant' && item.content ? (
                                            <MarkdownContent content={item.content} />
                                        ) : (
                                            item.content || (streaming ? <Spin size="small" /> : '')
                                        )}
                                    </div>
                                    {item.role === 'assistant' && citationPanel(item.citations)}
                                </div>
                            </div>
                        ))
                    )}
                    <div ref={bottomRef} />
                </div>
                <div className="chat-composer-wrap">
                    <div className="chat-composer">
                        <Input.TextArea
                            value={input}
                            onChange={(event) => setInput(event.target.value)}
                            onPressEnter={(event) => {
                                if (!event.shiftKey) {
                                    event.preventDefault();
                                    void send();
                                }
                            }}
                            autoSize={{ minRows: 1, maxRows: 6 }}
                            placeholder="输入问题，Enter 发送，Shift + Enter 换行"
                            disabled={streaming}
                        />
                        {streaming ? (
                            <Button danger icon={<StopOutlined />} onClick={() => abortRef.current?.abort()}>
                                停止
                            </Button>
                        ) : (
                            <Button type="primary" icon={<SendOutlined />} onClick={() => void send()} disabled={!input.trim()}>
                                发送
                            </Button>
                        )}
                    </div>
                    <div className="composer-hint">回答仅依据检索内容生成，请结合引用来源核验重要信息</div>
                </div>
            </main>
            <Modal
                title="重命名会话"
                open={renameOpen}
                onCancel={() => setRenameOpen(false)}
                onOk={renameSession}
                okButtonProps={{ disabled: !renameValue.trim() }}
            >
                <Input value={renameValue} maxLength={100} onChange={(event) => setRenameValue(event.target.value)} />
            </Modal>
        </div>
    );
}

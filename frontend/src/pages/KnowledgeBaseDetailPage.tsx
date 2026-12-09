import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
    ArrowLeftOutlined,
    DeleteOutlined,
    ReloadOutlined,
    UploadOutlined,
} from '@ant-design/icons';
import {
    App,
    Breadcrumb,
    Button,
    Card,
    Popconfirm,
    Space,
    Table,
    Tag,
    Tooltip,
    Typography,
    Upload,
} from 'antd';
import type { UploadProps } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { documentApi, knowledgeBaseApi, messageFromError } from '../api';
import type { DocumentStatus, KnowledgeBase, KnowledgeDocument } from '../types';

const statusMap: Record<DocumentStatus, { label: string; color: string }> = {
    pending: { label: '等待处理', color: 'default' },
    processing: { label: '处理中', color: 'processing' },
    indexed: { label: '已索引', color: 'success' },
    failed: { label: '处理失败', color: 'error' },
};

export default function KnowledgeBaseDetailPage() {
    const { id = '' } = useParams();
    const { message } = App.useApp();
    const [knowledgeBase, setKnowledgeBase] = useState<KnowledgeBase | null>(null);
    const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);

    const loadDocuments = useCallback(
        async (showLoading = true) => {
            if (showLoading) setLoading(true);
            try {
                setDocuments(await documentApi.list(id));
            } catch (error) {
                message.error(messageFromError(error));
            } finally {
                if (showLoading) setLoading(false);
            }
        },
        [id, message],
    );

    useEffect(() => {
        const load = async () => {
            try {
                setKnowledgeBase(await knowledgeBaseApi.get(id));
                await loadDocuments();
            } catch (error) {
                message.error(messageFromError(error));
                setLoading(false);
            }
        };
        void load();
    }, [id, loadDocuments, message]);

    const hasProcessing = documents.some(
        (document) => document.status === 'pending' || document.status === 'processing',
    );
    useEffect(() => {
        if (!hasProcessing) return;
        const timer = window.setTimeout(() => void loadDocuments(false), 3000);
        return () => window.clearTimeout(timer);
    }, [hasProcessing, documents, loadDocuments]);

    const customRequest: UploadProps['customRequest'] = async ({ file, onSuccess, onError }) => {
        setUploading(true);
        try {
            await documentApi.upload(id, file as File);
            message.success('上传成功，已开始建立索引');
            onSuccess?.('ok');
            await loadDocuments(false);
        } catch (error) {
            onError?.(error as Error);
            message.error(messageFromError(error));
        } finally {
            setUploading(false);
        }
    };

    const reindex = async (document: KnowledgeDocument) => {
        try {
            await documentApi.reindex(document.id);
            message.success('已提交重新索引任务');
            await loadDocuments(false);
        } catch (error) {
            message.error(messageFromError(error));
        }
    };

    const remove = async (document: KnowledgeDocument) => {
        try {
            await documentApi.remove(document.id);
            message.success('文档及其向量已删除');
            await loadDocuments(false);
        } catch (error) {
            message.error(messageFromError(error));
        }
    };

    const columns: ColumnsType<KnowledgeDocument> = [
        { title: '文件名', dataIndex: 'filename', ellipsis: true },
        {
            title: '大小',
            dataIndex: 'size',
            width: 110,
            render: (size: number) => (size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB` : `${(size / 1024 / 1024).toFixed(1)} MB`),
        },
        {
            title: '状态',
            dataIndex: 'status',
            width: 130,
            render: (status: DocumentStatus, document) => (
                <Tooltip title={document.error_message || undefined}>
                    <Tag color={statusMap[status].color}>{statusMap[status].label}</Tag>
                </Tooltip>
            ),
        },
        { title: '分块数', dataIndex: 'chunk_count', width: 90 },
        {
            title: '上传时间',
            dataIndex: 'created_at',
            width: 175,
            render: (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false }),
        },
        {
            title: '操作',
            width: 170,
            render: (_, document) => (
                <Space>
                    <Button
                        type="text"
                        title="重新索引"
                        icon={<ReloadOutlined />}
                        disabled={document.status === 'processing'}
                        onClick={() => reindex(document)}
                    />
                    <Popconfirm title="确定删除该文档及其向量吗？" onConfirm={() => remove(document)}>
                        <Button type="text" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                </Space>
            ),
        },
    ];

    return (
        <div className="page-container">
            <Breadcrumb
                items={[
                    { title: <Link to="/knowledge-bases">知识库管理</Link> },
                    { title: knowledgeBase?.name || '详情' },
                ]}
            />
            <div className="page-heading detail-heading">
                <div>
                    <Typography.Title level={3}>{knowledgeBase?.name || '知识库详情'}</Typography.Title>
                    <Typography.Paragraph type="secondary">
                        {knowledgeBase?.description || '上传文档后，系统会自动解析、分块并建立向量索引'}
                    </Typography.Paragraph>
                </div>
                <Space>
                    <Link to="/knowledge-bases">
                        <Button icon={<ArrowLeftOutlined />}>返回</Button>
                    </Link>
                    <Upload
                        accept=".pdf,.docx,.txt,.md"
                        showUploadList={false}
                        customRequest={customRequest}
                        disabled={uploading}
                    >
                        <Button type="primary" icon={<UploadOutlined />} loading={uploading}>
                            上传文档
                        </Button>
                    </Upload>
                </Space>
            </div>
            <Card className="content-card">
                <div className="table-toolbar">
                    <Typography.Text type="secondary">
                        支持 PDF、DOCX、TXT、Markdown，单文件不超过 50 MB。处理失败时可悬停状态查看原因。
                    </Typography.Text>
                    <Button icon={<ReloadOutlined />} onClick={() => loadDocuments()} />
                </div>
                <Table
                    rowKey="id"
                    columns={columns}
                    dataSource={documents}
                    loading={loading}
                    scroll={{ x: 900 }}
                    pagination={{ pageSize: 20, hideOnSinglePage: true }}
                />
            </Card>
        </div>
    );
}

import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons';
import {
    App,
    Button,
    Card,
    Form,
    Input,
    InputNumber,
    Modal,
    Popconfirm,
    Space,
    Table,
    Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { knowledgeBaseApi, messageFromError } from '../api';
import type { KnowledgeBase, KnowledgeBasePayload } from '../types';

const defaultValues: KnowledgeBasePayload = {
    name: '',
    description: '',
    chunk_size: 500,
    chunk_overlap: 80,
};

export default function KnowledgeBasesPage() {
    const { message } = App.useApp();
    const [form] = Form.useForm<KnowledgeBasePayload>();
    const [items, setItems] = useState<KnowledgeBase[]>([]);
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [editing, setEditing] = useState<KnowledgeBase | null>(null);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            setItems(await knowledgeBaseApi.list());
        } catch (error) {
            message.error(messageFromError(error));
        } finally {
            setLoading(false);
        }
    }, [message]);

    useEffect(() => {
        void load();
    }, [load]);

    const openModal = (item?: KnowledgeBase) => {
        setEditing(item ?? null);
        form.setFieldsValue(item ? { ...item } : defaultValues);
        setModalOpen(true);
    };

    const submit = async (values: KnowledgeBasePayload) => {
        setSubmitting(true);
        try {
            if (editing) {
                await knowledgeBaseApi.update(editing.id, values);
                message.success('知识库已更新');
            } else {
                await knowledgeBaseApi.create(values);
                message.success('知识库已创建');
            }
            setModalOpen(false);
            await load();
        } catch (error) {
            message.error(messageFromError(error));
        } finally {
            setSubmitting(false);
        }
    };

    const remove = async (item: KnowledgeBase) => {
        try {
            await knowledgeBaseApi.remove(item.id);
            message.success('知识库及其索引已删除');
            await load();
        } catch (error) {
            message.error(messageFromError(error));
        }
    };

    const columns: ColumnsType<KnowledgeBase> = [
        {
            title: '知识库名称',
            dataIndex: 'name',
            width: 220,
            render: (name: string, item) => <Link to={`/knowledge-bases/${item.id}`}>{name}</Link>,
        },
        {
            title: '描述',
            dataIndex: 'description',
            ellipsis: true,
            render: (value: string) => value || <span className="text-muted">暂无描述</span>,
        },
        { title: '文档数', dataIndex: 'document_count', width: 90 },
        {
            title: '分块配置',
            width: 150,
            render: (_, item) => `${item.chunk_size} / ${item.chunk_overlap}`,
        },
        {
            title: 'Embedding 模型',
            dataIndex: 'embedding_model',
            width: 210,
            ellipsis: true,
            render: (value: string) => value || <span className="text-muted">尚未建立索引</span>,
        },
        {
            title: '更新时间',
            dataIndex: 'updated_at',
            width: 175,
            render: (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false }),
        },
        {
            title: '操作',
            width: 150,
            fixed: 'right',
            render: (_, item) => (
                <Space>
                    <Button type="text" icon={<EditOutlined />} onClick={() => openModal(item)} />
                    <Popconfirm
                        title="删除知识库"
                        description="将同时删除全部文档、向量和索引，是否继续？"
                        okButtonProps={{ danger: true }}
                        onConfirm={() => remove(item)}
                    >
                        <Button type="text" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                </Space>
            ),
        },
    ];

    return (
        <div className="page-container">
            <div className="page-heading">
                <div>
                    <Typography.Title level={3}>知识库管理</Typography.Title>
                    <Typography.Paragraph type="secondary">
                        管理知识文档、文本分块和向量索引
                    </Typography.Paragraph>
                </div>
                <Button type="primary" icon={<PlusOutlined />} onClick={() => openModal()}>
                    新建知识库
                </Button>
            </div>
            <Card className="content-card">
                <Table
                    rowKey="id"
                    columns={columns}
                    dataSource={items}
                    loading={loading}
                    scroll={{ x: 1100 }}
                    pagination={false}
                />
            </Card>
            <Modal
                title={editing ? '编辑知识库' : '新建知识库'}
                open={modalOpen}
                onCancel={() => setModalOpen(false)}
                onOk={() => form.submit()}
                confirmLoading={submitting}
                destroyOnHidden
            >
                <Form form={form} layout="vertical" onFinish={submit} initialValues={defaultValues}>
                    <Form.Item
                        name="name"
                        label="名称"
                        rules={[{ required: true, whitespace: true, message: '请输入知识库名称' }]}
                    >
                        <Input maxLength={100} placeholder="例如：产品使用手册" />
                    </Form.Item>
                    <Form.Item name="description" label="描述">
                        <Input.TextArea rows={3} maxLength={500} placeholder="说明知识库的内容和用途" />
                    </Form.Item>
                    <Space size="large">
                        <Form.Item name="chunk_size" label="分块大小" rules={[{ required: true }]}>
                            <InputNumber min={100} max={4000} step={50} />
                        </Form.Item>
                        <Form.Item
                            name="chunk_overlap"
                            label="重叠长度"
                            rules={[
                                { required: true },
                                ({ getFieldValue }) => ({
                                    validator: (_, value: number) =>
                                        value < getFieldValue('chunk_size')
                                            ? Promise.resolve()
                                            : Promise.reject(new Error('重叠长度需小于分块大小')),
                                }),
                            ]}
                        >
                            <InputNumber min={0} max={3999} />
                        </Form.Item>
                    </Space>
                    <Typography.Text type="secondary">
                        修改分块配置只影响之后建立或重建的索引。
                    </Typography.Text>
                </Form>
            </Modal>
        </div>
    );
}

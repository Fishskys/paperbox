"""Allowlisted settings shared by the API and standalone worker processes."""
import json
import os
import tempfile
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / 'data/settings/runtime.json'

# Labels and units are part of the admin API. Only listed keys can override deployment values.
GROUPS = {
    '检索与排序': {
        'search_backend': '混合检索后端', 'rrf_keyword_weight': '关键词权重（Python）',
        'rrf_semantic_weight': '语义权重（Python）', 'catalog_snapshot_mb': '目录快照上限（MB）',
        'search_log_enabled': '记录检索日志', 'search_log_results_limit': '每次记录结果数',
    },
    '向量模型': {
        'embedding_providers': '向量提供商', 'embedding_provider': '使用的向量提供商',
        'embedding_texts_per_request': '每批文本数', 'embedding_timeout': '请求超时（秒）',
        'embedding_max_retries': '失败重试次数', 'query_vector_cache_size': '查询向量缓存条数',
    },
    '精排模型': {
        'rerank_providers': '精排提供商', 'rerank_provider': '使用的精排提供商',
        'rerank_enabled': '启用精排', 'rerank_candidates': '候选集倍数',
        'rerank_timeout': '请求超时（秒）', 'rerank_cache_size': '精排缓存条数',
    },
    '查询改写': {
        'query_rewrite_enabled': '启用查询改写', 'query_rewrite_url': '服务地址',
        'query_rewrite_model': '改写模型', 'query_rewrite_api_key': 'API 密钥',
        'query_rewrite_timeout': '请求超时（秒）', 'query_rewrite_max_chars': '最大字符数',
        'query_rewrite_max_tokens': '生成 Token 上限',
    },
    '导入与队列': {
        'ingest_download_timeout': '下载超时（秒）', 'ingest_max_file_mb': '单文件上限（MB）',
        'ingest_max_files_per_request': '每次上传文件数上限', 'ingest_max_request_mb': '单次上传上限（MB）',
        'ingest_concurrency': '并行处理任务数', 'ingest_upload_concurrency': '并行上传请求数',
        'ingest_queue_high_watermark': '批量上传限流队列深度（0 不限）',
    },
    '压缩包': {
        'ingest_archive_max_mb': '压缩包上限（MB）', 'ingest_archive_max_files': '文件数上限',
        'ingest_archive_max_uncompressed_mb': '解压后上限（MB）', 'ingest_archive_max_ratio': '最大解压倍数',
        'ingest_archive_ttl_hours': '临时文件保留（小时）', 'ingest_gc_interval_s': '临时文件清理间隔（秒）',
    },
    '解析与切块': {
        'parser_backend': '解析后端', 'parser_cache': '复用解析缓存', 'parser_max_pages': '页数上限（0 不限）',
        'parser_concurrency': '解析并发数', 'pdf_process_timeout': 'PDF 处理超时（秒）',
        'pdf_process_concurrency': 'PDF 处理并发数', 'chunk_mode': '切块方式',
        'chunk_semantic_threshold': '语义切分阈值', 'chunk_semantic_min_tokens': '语义切块最少 Token 数',
    },
    'Docling': {
        'docling_url': '解析服务地址', 'docling_ocr': '文字识别（OCR）', 'docling_table_mode': '表格识别模式',
        'docling_formula_enrichment': '公式识别', 'docling_formula_preset': '公式识别预设',
        'docling_document_timeout': '文档处理超时（秒）', 'docling_timeout': '请求超时（秒）',
        'docling_max_retries': '失败重试次数',
    },
    '图片提取': {
        'figure_auto_extract': '自动提取插图', 'figure_extract_concurrency': '提取并发数',
        'figure_extract_timeout': '提取超时（秒）', 'figure_render_dpi': '渲染 DPI',
        'figure_render_max_dpi': '最大 DPI', 'figure_max_pixels': '像素上限',
        'figure_thumbnail_max_edge': '缩略图最长边（像素）', 'figure_max_per_paper': '每篇图片上限',
        'figure_max_temp_bytes': '临时空间上限（字节）',
    },
    '清理与保留': {
        'trash_retention_days': '论文回收站保留（天）',
        'cleanup_auto_enabled': '自动清理', 'cleanup_interval_s': '清理间隔（秒）',
        'cleanup_preview_hours': '预览有效期（小时）', 'cleanup_batch_size': '每批清理条数',
        'cleanup_scan_limit': '扫描上限', 'cleanup_log_days': '日志保留（天）',
        'cleanup_search_days': '检索记录保留（天）', 'cleanup_job_days': '任务保留（天）',
        'cleanup_failed_job_days': '失败任务保留（天）', 'cleanup_cache_days': '缓存保留（天）',
        'cleanup_figure_days': '图片保留（天）',
    },
    '同步与监控': {
        'metadata_sync_interval_s': '元数据同步间隔（秒）', 'metadata_sync_batch_size': '每批同步条数',
        'health_probe_on_startup': '启动时探测依赖', 'health_http_timeout': '探测超时（秒）',
        'health_probe_retries': '探测重试次数', 'health_probe_cache_ttl': '探测缓存（秒）',
        'system_metrics_timeout_s': '指标采集超时（秒）', 'system_log_scan_bytes': '日志扫描上限（字节）',
        'log_level': '日志级别', 'log_max_bytes': '单个日志上限（字节）', 'log_backup_count': '日志备份份数',
    },
}
CATEGORIES = {'向量模型': '模型提供商', '精排模型': '模型提供商', '压缩包': '导入与队列'}
LABELS = {key: label for group in GROUPS.values() for key, label in group.items()}
RESTART = {
    *GROUPS['查询改写'], 'embedding_providers', 'embedding_provider', 'rerank_providers',
    'rerank_provider', 'rerank_enabled', 'query_vector_cache_size', 'rerank_cache_size',
    'ingest_concurrency', 'ingest_upload_concurrency', 'ingest_queue_high_watermark', 'ingest_gc_interval_s',
    'parser_concurrency', 'pdf_process_concurrency', 'figure_extract_concurrency', 'cleanup_interval_s',
    'health_probe_on_startup', 'health_probe_retries', 'log_level', 'log_max_bytes', 'log_backup_count',
}


def read() -> tuple[str, dict]:
    try:
        data = json.loads(PATH.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return 'initial', {}
    if not isinstance(data['values'], dict) or data['values'].keys() - LABELS.keys():
        raise ValueError('Invalid runtime settings')
    return data['revision'], data['values']


def write(revision: str, values: dict) -> None:
    PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PATH.parent) as directory:
        path = Path(directory) / PATH.name
        with path.open('w') as temp:
            path.chmod(0o600)
            json.dump({'revision': revision, 'values': values}, temp, allow_nan=False)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(path, PATH)

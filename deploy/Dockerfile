# 告警故障处理系统最小镜像 (运行时零第三方依赖; 仅数据目录与脚本)
# 构建: docker build -f deploy/Dockerfile -t otn-alarm-kb .
# 运行: docker run -p 8600:8600 --rm otn-alarm-kb
FROM python:3.13-slim

WORKDIR /srv/otn-alarm-kb

# 运行时只需要工具链脚本 + 步骤图数据 (SOP 原文供抽屉展示, 一并拷入)
COPY tools/ ./tools/
COPY OTN告警性能知识库/06-告警处理流程SOP/ ./OTN告警性能知识库/06-告警处理流程SOP/
COPY FonsWeaver告警性能知识库/06-告警处理流程SOP/ ./FonsWeaver告警性能知识库/06-告警处理流程SOP/

EXPOSE 8600

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8600/healthz', timeout=2)"

# --host 0.0.0.0 供容器外访问; 生产建议配合 --token (构建时注入)
CMD ["python3", "tools/sop_web.py", "--host", "0.0.0.0", "--port", "8600", "--no-open"]

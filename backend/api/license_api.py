"""授权相关接口（整体授权：一个授权码覆盖全部功能）。

- GET  /api/license/status      当前整体授权状态（前端锁定判断的唯一来源）
- POST /api/license/activate    授权码激活（可临时指定服务器地址）
- POST /api/license/verify      主动联网校验（心跳）
- POST /api/license/deactivate  清除本机授权
- GET  /api/license/fingerprint 本机硬件指纹（客服解绑用）
- GET  /api/license/features    授权覆盖范围（整体授权单一标识）与当前状态
"""

import logging

from flask import jsonify, request

from backend.license.features import (
    FEATURE_KEYS,
    FEATURE_LABELS,
    FULL_ACCESS_DESCRIPTION,
    FULL_ACCESS_KEY,
    FULL_ACCESS_LABEL,
)
from backend.license.fingerprint import fingerprint_source, get_hardware_fingerprint
from backend.license.service import get_license_service

logger = logging.getLogger('黑虎AI智剪')


def register_license_routes(app):
    service = get_license_service()

    @app.route('/api/license/status', methods=['GET'])
    def license_status():
        refresh = str(request.args.get('refresh', '')).lower() in {'1', 'true', 'yes'}
        if refresh:
            service.check_online()
        else:
            service.verify_local()
        return jsonify({'code': 0, 'msg': 'success', 'data': service.public_state()})

    @app.route('/api/license/activate', methods=['POST'])
    def license_activate():
        payload = request.get_json(silent=True) or {}
        code = str(payload.get('authorization_code') or payload.get('code') or '').strip()
        server_url = str(payload.get('server_url') or '').strip()
        if not code:
            return jsonify({'code': 1, 'msg': '请输入授权码', 'data': service.public_state()}), 400
        result = service.activate(code, server_url=server_url)
        logger.info('授权激活结果 ok=%s code=%s msg=%s', result.ok, result.code, result.message)
        return jsonify(result.to_dict()), (200 if result.ok else 400)

    @app.route('/api/license/verify', methods=['POST'])
    def license_verify():
        service.verify_local()
        ok = service.check_online()
        state = service.public_state()
        return jsonify({
            'code': 0 if ok else 1,
            'msg': '校验通过' if ok else (state.get('message') or '校验失败'),
            'data': state,
        })

    @app.route('/api/license/deactivate', methods=['POST'])
    def license_deactivate():
        return jsonify(service.deactivate().to_dict())

    @app.route('/api/license/fingerprint', methods=['GET'])
    def license_fingerprint():
        return jsonify({
            'code': 0,
            'msg': 'success',
            'data': {
                'hardware_fingerprint': get_hardware_fingerprint(),
                'source': fingerprint_source(),
            },
        })

    @app.route('/api/license/features', methods=['GET'])
    def license_features():
        return jsonify({
            'code': 0,
            'msg': 'success',
            'data': {
                'features': [
                    {'key': key, 'label': FEATURE_LABELS.get(key, FULL_ACCESS_LABEL)}
                    for key in FEATURE_KEYS
                ],
                'feature': FULL_ACCESS_KEY,
                'label': FULL_ACCESS_LABEL,
                'description': FULL_ACCESS_DESCRIPTION,
                'status': service.public_state(),
            },
        })

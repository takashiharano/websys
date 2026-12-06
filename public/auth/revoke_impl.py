# Revocation Endpoint
# Copyright 2026 Takashi Harano
# Released under the MIT License

import os
import sys

ROOT_DIR = '../'

sys.path.append(os.path.join(os.path.dirname(__file__), ROOT_DIR + 'websys'))
import websys
import authmgr
import util

#------------------------------------------------------------------------------
# RFC 7009 Section 2.1: revocation request (partially conforms)
def proc_revoke():
    token = websys.get_request_param('token', '')
    if not token or util.typename(token) == 'list':
        return 'INVALID_REQUEST'

    try:
        authmgr.revoke(token)
    except Exception as e:
        return str(e)

    return 'OK'

#------------------------------------------------------------------------------
def send_result_response(status):
    # RFC 7009 Section 2.2: revocation response (partially conforms)
    status_map = {
        'OK': {'http_status': 200, 'error': None},
        'INVALID_REQUEST': {'http_status': 400, 'error': 'invalid_request'},
        'METHOD_NOT_ALLOWED': {'http_status': 405, 'error': 'method_not_allowed'},
        'UNSUPPORTED_MEDIA_TYPE': {'http_status': 415, 'error': 'unsupported_media_type'},
        'SYSTEM_BUSY': {'http_status': 503, 'error': 'system_busy'}
    }

    headers = [
        {'Cache-Control': 'no-store'},
        {'Pragma': 'no-cache'}
    ]

    default_status = {'http_status': 500, 'error': 'internal_server_error'}
    response_status = status_map.get(status, default_status)
    http_status = response_status['http_status']
    error = response_status['error']

    if http_status == 405:
        headers.append({'Allow': 'POST'})

    if error is None:
        result = {'status': 'OK'}
    else:
        result = {'error': error}

    util.send_response(result, 'application/json', headers=headers, status=http_status)

#------------------------------------------------------------------------------
def main():
    websys.init(http_scramble=False)
    method = os.environ.get('REQUEST_METHOD', 'GET')

    if method == 'POST':
        content_type = websys.get_content_type()
        if content_type == 'application/x-www-form-urlencoded':
            status = proc_revoke()
        else:
            status = 'UNSUPPORTED_MEDIA_TYPE'
    else:
        status = 'METHOD_NOT_ALLOWED'

    send_result_response(status)

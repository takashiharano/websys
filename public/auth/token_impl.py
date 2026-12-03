# Token Endpoint
# Copyright 2026 Takashi Harano
# Released under the MIT License

import os
import sys

ROOT_DIR = '../'

sys.path.append(os.path.join(os.path.dirname(__file__), ROOT_DIR + 'websys'))
import websysconf
import websys
import util

#------------------------------------------------------------------------------
def proc_login():
    username = websys.get_request_param('username', '')
    password = websys.get_request_param('password', '')

    if not username or not password:
        return {'status': 'INVALID_REQUEST'}

    context = websys.WebContext()
    pw_hash = util.hash(password + username, websysconf.HASH_ALGORITHM)

    login_result = websys.login(context, username, pw_hash, api_login=True)

    status = login_result['status']

    result = {'status': status}
    if status == 'OK':
        result['access_token'] = login_result['body']['sid']

    return result

#------------------------------------------------------------------------------
def send_result_response(login_result):
    status_map = {
        'OK': {'http_status': 200, 'error': None},
        'INVALID_REQUEST': {'http_status': 400, 'error': 'invalid_request'},
        'FAILED': {'http_status': 400, 'error': 'invalid_grant'},
        'EXPIRED': {'http_status': 400, 'error': 'invalid_grant'},
        'DISABLED': {'http_status': 400, 'error': 'invalid_grant'},
        'LOCKED': {'http_status': 400, 'error': 'invalid_grant'},
        'NEED_PWD_CHG': {'http_status': 400, 'error': 'invalid_grant'},
        'METHOD_NOT_ALLOWED': {'http_status': 405, 'error': 'method_not_allowed'},
        'UNSUPPORTED_MEDIA_TYPE': {'http_status': 415, 'error': 'unsupported_media_type'},
        'SYSTEM_BUSY': {'http_status': 503, 'error': 'system_busy'}
    }

    headers = [
        {'Cache-Control': 'no-store'},
        {'Pragma': 'no-cache'}
    ]

    status = login_result['status']
    default_status = {'http_status': 500, 'error': 'internal_server_error'}
    response_status = status_map.get(status, default_status)
    http_status = response_status['http_status']
    error = response_status['error']

    if http_status == 405:
        headers.append({'Allow': 'POST'})

    result = build_api_login_result(login_result, error)
    util.send_response(result, 'application/json', headers=headers, status=http_status)

def build_api_login_result(login_result, error):
    if error is None:
        access_token = login_result['access_token']
        expires_in = websysconf.API_TOKEN_VALIDITY_SEC
        result = {
            'access_token': access_token,
            'token_type': 'Bearer',
            'expires_in': expires_in
        }
    else:
        result = {'error': error}

    return result

#------------------------------------------------------------------------------
def main():
    websys.init(http_scramble=False)
    method = os.environ.get('REQUEST_METHOD', 'GET')

    if method == 'POST':
        content_type = websys.get_content_type()
        if content_type == 'application/x-www-form-urlencoded':
            result = proc_login()
        else:
            result = {'status': 'UNSUPPORTED_MEDIA_TYPE'}
    else:
        result = {'status': 'METHOD_NOT_ALLOWED'}

    send_result_response(result)

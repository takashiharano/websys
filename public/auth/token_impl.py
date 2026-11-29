# Token Endpoint
# Copyright 2026 Takashi Harano
# Released under the MIT License

import os
import sys

ROOT_DIR = '../'

sys.path.append(os.path.join(os.path.dirname(__file__), ROOT_DIR + 'libs'))
import util

sys.path.append(os.path.join(os.path.dirname(__file__), ROOT_DIR + 'websys'))
import websysconf
import websys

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
        'OK': 200,
        'INVALID_REQUEST': 400,
        'FAILED': 403,
        'EXPIRED': 403,
        'DISABLED': 403,
        'LOCKED': 403,
        'NEED_PWD_CHG': 403,
        'METHOD_NOT_ALLOWED': 405,
        'UNSUPPORTED_MEDIA_TYPE': 415,
        'SYSTEM_BUSY': 503
    }

    headers = [
        {'Cache-Control': 'no-store'},
        {'Pragma': 'no-cache'}
    ]

    status = login_result['status']
    http_status = status_map.get(status, 500)

    if http_status == 405:
        headers.append({'Allow': 'POST'})

    result = build_api_login_result(login_result, http_status)

    util.send_response(result, 'application/json', headers=headers, status=http_status)

def build_api_login_result(login_result, http_status):
    status = login_result['status']

    if status == 'OK':
        access_token = login_result['access_token']
        expires_in = websysconf.API_TOKEN_VALIDITY_SEC
        result = {
            'access_token': access_token,
            'token_type': 'Bearer',
            'expires_in': expires_in
        }
    else:
        error_status = status
        if http_status == 500:
            error_status = 'INTERNAL_SERVER_ERROR'
        result = {'error': error_status}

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

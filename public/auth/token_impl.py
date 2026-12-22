# Token Endpoint
# Copyright 2026 Takashi Harano
# Released under the MIT License

import os
import sys

ROOT_DIR = '../'

sys.path.append(os.path.join(os.path.dirname(__file__), ROOT_DIR + 'websys'))
import websysconf
import util
import websys
import authmgr

#------------------------------------------------------------------------------
def proc_issue():
    # RFC 6749 Section 4.3: password-based grant (reference)
    username = websys.get_request_param('username', '')
    password = websys.get_request_param('password', '')

    if not username or not password:
        return {'status': 'INVALID_REQUEST'}

    context = websys.WebContext()
    pw_hash = util.get_hash_string(password + username, websysconf.HASH_ALGORITHM)

    login_result = websys.login(context, username, pw_hash, api_login=True)

    status = login_result['status']

    result = {'status': status}
    if status == 'OK':
        body = login_result['body']
        result['access_token'] = body['access_token']
        result['refresh_token'] = body['refresh_token']

    return result

#------------------------------------------------------------------------------
# RFC 6749 Section 6: refresh token grant (partially conforms)
def proc_refresh():
    refresh_token = websys.get_request_param('refresh_token', '')
    if not refresh_token:
        return {'status': 'INVALID_REQUEST'}

    try:
        result = authmgr.refresh(refresh_token)
        result['status'] = 'OK'
    except Exception as e:
        result = {'status': str(e)}
    return result

#------------------------------------------------------------------------------
def proc_token():
    params = util.get_request_param_as_dict(websys.get_request_query())
    for key in params:
        if util.typename(params[key]) == 'list':
            return {'status': 'INVALID_REQUEST'}

    grant_type = websys.get_request_param('grant_type')
    if grant_type is None:
        return proc_issue()

    if grant_type == 'refresh_token':
        return proc_refresh()

    return {'status': 'UNSUPPORTED_GRANT_TYPE'}

#------------------------------------------------------------------------------
def build_issued_token_info(process_result):
    access_token = process_result['access_token']
    refresh_token = process_result['refresh_token']
    expires_in = websysconf.ACCESS_TOKEN_VALIDITY_SEC
    refresh_expires_in = websysconf.REFRESH_TOKEN_VALIDITY_SEC

    # RFC 6749 Section 5.1: token response fields (conforms, with extensions)
    info = {
        'access_token': access_token,
        'token_type': 'Bearer',
        'expires_in': expires_in,
        'refresh_token': refresh_token,
        'refresh_expires_in': refresh_expires_in
    }

    return info

#------------------------------------------------------------------------------
def send_result_response(process_result):
    # RFC 6749 Section 5.2: error responses (partially conforms)
    status_map = {
        'OK': {'http_status': 200, 'error': None},
        'INVALID_REQUEST': {'http_status': 400, 'error': 'invalid_request'},
        'UNSUPPORTED_GRANT_TYPE': {'http_status': 400, 'error': 'unsupported_grant_type'},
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

    status = process_result['status']
    default_status = {'http_status': 500, 'error': 'internal_server_error'}
    response_status = status_map.get(status, default_status)
    http_status = response_status['http_status']
    error = response_status['error']

    if http_status == 405:
        headers.append({'Allow': 'POST'})

    if error is None:
        response = build_issued_token_info(process_result)
    else:
        response = {'error': error}

    util.send_response(response, 'application/json', headers=headers, status=http_status)

#------------------------------------------------------------------------------
def main():
    websys.init(http_scramble=False)
    method = os.environ.get('REQUEST_METHOD', 'GET')

    # RFC 6749 Section 3.2: POST requirement (conforms)
    if method == 'POST':
        content_type = websys.get_content_type()
        if content_type == 'application/x-www-form-urlencoded':
            result = proc_token()
        else:
            result = {'status': 'UNSUPPORTED_MEDIA_TYPE'}
    else:
        result = {'status': 'METHOD_NOT_ALLOWED'}

    send_result_response(result)

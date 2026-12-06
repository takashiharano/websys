#==============================================================================
# Auth Manager
# Copyright 2020 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import websysconf
import util
import websys
import logger
import sessionmgr
import usermgr

#------------------------------------------------------------------------------
# login
#  uid
#  pw_hash: HASH(pw + uid)
#------------------------------------------------------------------------------
def login(uid, pw_hash, api_login=False):
    host = websys.get_host_name()
    if websys.synchronize_start():
        try:
            ret = do_login(uid, pw_hash, host, api_login)
        finally:
            websys.synchronize_end()
        return ret
    raise Exception('SYSTEM_BUSY')

def do_login(uid, pw_hash, host, api_login):
    auth_result = authenticate(uid, pw_hash)

    auth_status = auth_result['status']

    if auth_status != 'OK':
        if auth_status == 'USER_NOT_FOUND':
            write_login_log(auth_status, '', host)
            auth_status = 'FAILED'
        else:
            write_login_log(auth_status, uid, host)
        raise Exception(auth_status)

    user_info = auth_result['user_info']
    user_status_info = auth_result['user_status_info']

    status = 'OK'
    flags = user_info['flags']
    if flags & usermgr.U_FLG_NEED_PW_CHANGE:
        status = 'NEED_PWD_CHG'
        if api_login:
            write_login_log(status, uid, host)
            raise Exception(status)

    session_bundle = sessionmgr.create_and_register_session_info(uid, host, api_login)
    new_session_info = session_bundle['session_info']
    now = new_session_info['time']

    user_status_info['last_access'] = now
    user_status_info['last_login'] = now
    user_status_info['login_failed_count'] = 0
    user_status_info['login_failed_time'] = 0
    usermgr.write_user_status_info(uid, user_status_info)

    sid = new_session_info['sid']
    sessionmgr.write_user_timeline_log(uid, sid, now, 'LOGIN')

    sessionmgr.set_current_session_info_to_global(new_session_info)
    write_login_log(status, uid, host, new_session_info)

    login_result = {
        'status': status,
        'session_info': new_session_info,
        'user_info': user_info
    }

    if api_login:
        login_result['issued_tokens'] = session_bundle['issued_tokens']

    return login_result

def authenticate(uid, pw_hash):
    status = 'OK'
    user_info = usermgr.get_user_info(uid)
    user_status_info = None

    while True:
        if user_info is None:
            status = 'USER_NOT_FOUND'
            break

        if usermgr.is_disabled(user_info):
            status = 'DISABLED'
            break

        LOGIN_FAILURE_MAX = websysconf.LOGIN_FAILURE_MAX
        LOGIN_LOCK_PERIOD_SEC = websysconf.LOGIN_LOCK_PERIOD_SEC
        now = util.get_timestamp()
        user_status_info = usermgr.load_user_status_info(uid)

        if LOGIN_FAILURE_MAX > 0 and user_status_info['login_failed_count'] >= LOGIN_FAILURE_MAX:
            diff_t = now - user_status_info['login_failed_time']
            if LOGIN_LOCK_PERIOD_SEC == 0 or diff_t <= LOGIN_LOCK_PERIOD_SEC:
                status = 'LOCKED'
                break
            else:
                user_status_info['login_failed_count'] = 0
                user_status_info['login_failed_time'] = 0

        if usermgr.is_expired(user_info, now):
            status = 'EXPIRED'
            break

        user_pw_hash = usermgr.get_user_password_hash(uid)
        pw_hash2 = util.hash(pw_hash, websysconf.HASH_ALGORITHM)
        if pw_hash2 != user_pw_hash:
            user_status_info['login_failed_count'] += 1
            user_status_info['login_failed_time'] = now
            usermgr.write_user_status_info(uid, user_status_info)
            status = 'FAILED'

        break

    result = {
        'status': status,
        'user_info': user_info,
        'user_status_info': user_status_info
    }
    return result

#------------------------------------------------------------------------------
# Refresh tokens
#------------------------------------------------------------------------------
def refresh(token):
    if not websys.synchronize_start():
        raise Exception('SYSTEM_BUSY')

    try:
        return do_refresh(token)
    finally:
        websys.synchronize_end()

def do_refresh(token):
    now = util.get_timestamp()
    token_entry = sessionmgr.find_token(token, 'refresh_token')
    if token_entry is None:
        raise Exception('FAILED')

    session = token_entry['session_info']
    token_info = token_entry['token_info']

    # RFC 9700 Section 4.14.2: refresh token rotation (partially conforms)
    if token_info['used']:
        sessionmgr.clear_session(session['sid'], status='TOKEN_REUSE')
        raise Exception('FAILED')

    if now >= token_info['exp']:
        raise Exception('EXPIRED')

    uid = session['uid']
    user_info = usermgr.get_user_info(uid)
    if not verify_session(session, user_info):
        raise Exception('FAILED')
    if user_info['flags'] & usermgr.U_FLG_NEED_PW_CHANGE:
        raise Exception('NEED_PWD_CHG')

    return sessionmgr.rotate_tokens(session, now)

#------------------------------------------------------------------------------
# logout
# return cleared session info
#------------------------------------------------------------------------------
def logout(sid, renew=False):
    session = None
    if websys.synchronize_start():
        try:
            session = sessionmgr.clear_session(sid, renew)
        finally:
            websys.synchronize_end()
    return session

#------------------------------------------------------------------------------
def revoke(token):
    if not websys.synchronize_start():
        raise Exception('SYSTEM_BUSY')

    try:
        token_entry = sessionmgr.find_token(token)
        if token_entry is not None:
            now = util.get_timestamp()
            token_info = token_entry['token_info']
            is_used = token_info.get('used', False)
            if not is_used and now < token_info['exp']:
                session = token_entry['session_info']
                sid = session['sid']
                sessionmgr.clear_session(sid)
    finally:
        websys.synchronize_end()

#------------------------------------------------------------------------------
# verify_session
#------------------------------------------------------------------------------
def verify_session(session_info, user_info):
    status = _verify_session(session_info=session_info, user_info=user_info)
    return status == 'OK'

def _verify_session(session_info, user_info):
    status = 'OK'

    if session_info is None:
        status = 'SESSION_INFO_NOT_FOUND'
    elif user_info is None:
        status = 'USER_INFO_NOT_FOUND'
    elif session_info['uid'] != user_info['uid']:
        status = 'SESSION_USER_MISMATCH'
    elif usermgr.is_disabled(user_info):
        status = 'USER_IS_DISABLED'

    return status

#------------------------------------------------------------------------------
# Write Login Log
#------------------------------------------------------------------------------
def write_login_log(status, uid, host, session_info=None):
    sid = ''
    if session_info is not None:
        sid = session_info['sid']

    addr = websys.get_ip_addr()
    ua = websys.get_user_agent()

    logger.write_status_log('LOGIN', status, uid, addr, host, ua, sid)

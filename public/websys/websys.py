#==============================================================================
# Web System - Basic Functions
# Copyright 2020 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import websysenv
import websysconf
import util
import xb64

sys.path.append(os.path.join(os.path.dirname(__file__), 'bin'))
import usermgr
import groupmgr
import sessionmgr
import authmgr

LOCK_FILE_PATH = websysconf.LOCK_FILE_PATH
g_root_path = ''
query = None
query_cached = False
g_http_scramble = websysconf.DEFAULT_HTTP_SCRAMBLE

current_context = None

def init(http_scramble=None):
    global g_http_scramble
    if http_scramble is None:
        http_scramble = websysconf.DEFAULT_HTTP_SCRAMBLE
    g_http_scramble = http_scramble
    reset_request_query_cache()

#------------------------------------------------------------------------------
# set root path
#------------------------------------------------------------------------------
def set_root_path(path):
    global g_root_path
    g_root_path = path

#-----------------
# WebContext Class
#-----------------
class WebContext:
    def __init__(self):
        self.status = ''
        self.auth_type = None
        self.session_info = None
        self.user_info = None
        self.authenticated = False
        self.authorized = False
        self.all_group_info = None
        self.all_group_info_loaded = False
        self.timestamp = None

    def get_auth_type(self):
        return self.auth_type

    def set_auth_type(self, auth_type):
        self.auth_type = auth_type

    def get_status(self):
        return self.status

    def set_status(self, status):
        self.status = status

    def is_authenticated(self):
        return self.authenticated

    def set_authenticated(self, authenticated):
        self.authenticated = authenticated

    def is_authorized(self):
        return self.authorized

    def set_authorized(self, authorized):
        self.authorized = authorized

    def get_session_info(self):
        return self.session_info

    def set_session_info(self, session_info):
        self.session_info = sessionmgr.get_public_session_info(session_info)

    #------------------------------------------------------
    # get_user_info
    #
    # Returns:
    # user: {
    #   "uid": "root",
    #   "full_name": "root",
    #   "native_name": "root_L",
    #   "kana_name": "",
    #   "localized_name": "root_L",
    #   "is_admin": true,
    #   "groups": "GROUP1 GROUP2",
    #   "privileges": "PRIVILEGE1 PRIVILEGE2",
    #   "flags": 0,
    #   "status": 0,
    #   "created_at": 1667047612.967891,
    #   "updated_at": 1667047612.967891,
    #   "pw_changed_at": 1667047612.967891
    # }
    #
    # or None
    #------------------------------------------------------
    def get_user_info(self):
        return self.user_info

    def set_user_info(self, user_info):
        self.user_info = user_info

    def get_session_id(self):
        session_info = self.session_info
        if session_info is not None and 'sid' in session_info:
            return session_info['sid']
        return None

    def get_user_id(self):
        user_info = self.user_info
        if user_info is not None and 'uid' in user_info:
            return user_info['uid']
        return None

    def get_user_full_name(self):
        user_info = self.user_info
        if user_info is not None and 'full_name' in user_info:
            return user_info['full_name']
        return ''

    def get_user_native_name(self):
        user_info = self.user_info
        if user_info is not None and 'native_name' in user_info:
            return user_info['native_name']
        return ''

    def get_user_kana_name(self):
        user_info = self.user_info
        if user_info is not None and 'kana_name' in user_info:
            return user_info['kana_name']
        return ''

    def get_user_localized_name(self):
        user_info = self.user_info
        if user_info is not None and 'localized_name' in user_info:
            return user_info['localized_name']
        return ''

    def is_admin(self):
        user_info = self.user_info
        if user_info is not None:
            if 'is_admin' in user_info and user_info['is_admin']:
                return True
        return False

    # group_name: case-insensitive
    def is_member_of(self, group_name):
        user_info = self.user_info
        if user_info is None:
            return False
        return usermgr.is_member_of(user_info, group_name)

    def get_groups(self):
        user_info = self.user_info
        if user_info is None:
            return []

        if 'groups' not in user_info:
            return []

        groups = user_info['groups']
        group_list = groups.split(' ')
        return group_list

    def get_all_group_info(self):
        if not self.all_group_info_loaded:
            self.all_group_info = groupmgr.get_all_group_info()
            self.all_group_info_loaded = True
        return self.all_group_info

    # priv_name: case-insensitive
    def has_privilege(self, priv_name):
        user_info = self.user_info
        if user_info is None:
            return False
        return usermgr.has_privilege(user_info, priv_name)

    # Returns if the user has privilege in privileges or groups
    # priv_name: case-insensitive
    def has_permission(self, priv_name):
        if not self.is_authenticated():
            return False

        permitted = self.has_privilege(priv_name)

        if not permitted:
            group_ids = self.get_groups()
            all_group_info = self.get_all_group_info()
            permitted = groupmgr.has_privilege_in_groups(group_ids, priv_name, groups=all_group_info)

        return permitted

    def get_timestamp(self):
        return self.timestamp

    def set_timestamp(self, ts):
        self.timestamp = ts

#------------------------------------------------------------------------------
# RFC 6750 Section 2.1: Bearer credential syntax (conforms)
def get_bearer_token(authorization):
    m = util.str_find(authorization.strip(), r'\A(?i:Bearer) +([A-Za-z0-9._~+/\-]+=*)\Z')
    if m is None:
        return None
    return m.group(1)

#------------------------------------------------------------------------------
# on access
#------------------------------------------------------------------------------
def on_access():
    reset_request_query_cache()

    #context = {
    #    'status': '',
    #    'session_info': None,
    #    'user_info': None,
    #    'authorized': False
    #}
    context = WebContext()

    set_context_to_global(context)
    sessionmgr.set_current_session_info_to_global(None)

    authorization = os.environ.get('HTTP_AUTHORIZATION')

    sid = None
    access_token = None

    if authorization is None:
        sid = util.get_cookie_val(websysconf.SESSION_COOKIE_NAME)
        if sid is not None:
            context.set_auth_type('cookie')

        method = os.environ.get('REQUEST_METHOD', '')
        if method not in ('GET', 'HEAD', 'OPTIONS'):
            # RFC 6454 Section 7: Origin header (reference)
            origin = os.environ.get('HTTP_ORIGIN', '')
            if origin != websysenv.CSRF_ALLOWED_ORIGIN:
                context.set_status('FORBIDDEN')
                return context
    else:
        context.set_auth_type('bearer')
        init(http_scramble=False)

        access_token = get_bearer_token(authorization)
        if access_token is None:
            context.set_status('INVALID_REQUEST')
            return context

    host = ''
    if access_token is not None or (sid is not None and not sid.startswith('x_')):
        host = get_host_name()

    if synchronize_start():
        try:
            context.set_status('OK')
            context = _on_access(context, sid, access_token, host)
        finally:
            synchronize_end()
    else:
        context.set_status('SYSTEM_BUSY')

    return context

def _on_access(context, sid, access_token, host):
    now = util.get_timestamp()
    now_ms = int(now * 1000)
    is_managed = False
    is_bearer = context.get_auth_type() == 'bearer'
    sessions = sessionmgr.get_all_sessions_info(clear_expired=True, now=now)

    session_info = None
    if is_bearer:
        token_entry = sessionmgr.find_token(access_token, 'access_token', sessions)
        if token_entry is not None:
            token_info = token_entry['token_info']
            if now < token_info['exp']:
                session_info = token_entry['session_info']
    elif sid in sessions and sessionmgr.is_ui_session(sid):
        session_info = sessions[sid]

    if session_info is not None:
        sid = session_info['sid']
        uid = session_info['uid']
        user_info = usermgr.get_user_info(uid)

        if not authmgr.verify_session(session_info, user_info):
            if is_bearer:
                context.set_status('INVALID_TOKEN')
            return context

        if is_bearer and user_info['flags'] & usermgr.U_FLG_NEED_PW_CHANGE:
            context.set_status('NEED_PWD_CHG')
            return context

        is_managed = True
    elif is_bearer:
        context.set_status('INVALID_TOKEN')
        return context
    else:
        # Anonymous
        anonymous_session_sec = sessionmgr.get_anonymous_session_period_sec()
        if anonymous_session_sec <= 0:
            return context

        ts = util.get_cookie_val('ts')
        if ts is None:
            ts = now_ms
        ts = util.to_int(ts)

        uid = None
        if sid is None or not sid.startswith('x_'):
            # New session
            session_info = sessionmgr.create_new_session_info(uid, now, host)
            ts = now_ms
        else:
            # Session already exists
            session_info = sessionmgr.build_session_info(sid, uid, now, host)

        context.set_timestamp(ts)

    if is_managed:
        app_id = get_app_id()
        session_info = sessionmgr.update_last_access_info(uid, sid, app_id, host)

        if session_info is None:
            if is_bearer:
                context.set_status('INVALID_TOKEN')
            return context

        context.set_user_info(user_info) # see usermgr.create_new_user() for object fields
        context.set_authenticated(True)

        authorized = True

        flags = user_info['flags']
        if flags & usermgr.U_FLG_NEED_PW_CHANGE:
            authorized = False

        context.set_authorized(authorized)

    sessionmgr.set_current_session_info_to_global(session_info)
    context.set_session_info(session_info)

    return context

def get_app_id():
    app_id = get_request_param('_appid', None)
    if app_id is None:
        uri = os.environ.get('REQUEST_URI', '')
        simple_path = util.extract_string(uri, r'.*\/([^/?]+)\/.*')
        if simple_path == '':
            simple_path = '/'
        app_id = 'path:' + simple_path
    app_id = util.replace(app_id, r'[\x00-\x1f\x7f]', ' ')
    return app_id

def get_current_context_from_global():
    global current_context
    return current_context

def set_context_to_global(context):
    global current_context
    current_context = context

#------------------------------------------------------------------------------
# Get Request Param
#------------------------------------------------------------------------------
def reset_request_query_cache():
    global query
    global query_cached

    query = None
    query_cached = False

def get_request_query():
    global query
    global query_cached

    if query_cached:
        return query

    q = util.get_query()

    if q is not None and util.typename(q) != 'FieldStorage':
        if g_http_scramble:
            q = util.replace(q, '&?_trcid=.+', '')
            try:
                q = xb64.decode_to_string(q, websysconf.SCRAMBLE_KEY_1)
            except:
                pass

    query = q
    query_cached = True

    return query

def get_request_param(key=None, default=None):
    content_type = get_content_type()
    if content_type in ('multipart/form-data', 'application/json'):
        return default

    q = get_request_query()

    if q is None or util.typename(q) == 'FieldStorage':
        return default

    if key is not None:
        if q == '':
            q = None
        else:
            q = util.get_request_param(key, q=q)

    if q is None:
        q = default
    elif key is None:
        q = util.decode_uri(q)

    return q

def get_request_param_as_int(key=None, default=0):
    p = get_request_param(key)
    try:
        v = int(p)
    except:
        v = default
    return v

def get_request_param_as_bool(key=None, as_true='true'):
    p = get_request_param(key)
    return p == as_true

def get_raw_request_param(key=None, default=None):
    return get_request_param(key, default)

def get_content_type():
    content_type = os.environ.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower()
    return content_type

#------------------------------------------------------------------------------
# login
#------------------------------------------------------------------------------
def login(context, uid, pw_hash, api_login=False):
    if not api_login:
        invalidate_existing_session(context)

    try:
        login_result = authmgr.login(uid, pw_hash, api_login)
        session_info = login_result['session_info']
        user_info = login_result['user_info']

        context.set_session_info(session_info)
        context.set_user_info(user_info)

        sid = session_info['sid']
        status = login_result['status']

        context.set_authenticated(True)
        context.set_authorized(status == 'OK')

        body = {
            'sid': sid
        }
        for key in user_info:
            body[key] = user_info[key]

        if api_login:
            body.update(login_result['issued_tokens'])

    except Exception as e:
        status = str(e)
        body = None
        util.sleep(0.5)

    return {'status': status, 'body': body}

#---
def invalidate_existing_session(context):
    current_sid = context.get_session_id()
    if current_sid is not None:
        cleared_session = authmgr.logout(current_sid, renew=True)
        if cleared_session is not None:
            now = util.get_timestamp()
            timestamp_millis = int(now * 1000)
            session_info = sessionmgr.create_new_session_info(None, now, '')
            context.set_session_info(session_info)
            context.set_user_info(None)
            context.set_authenticated(False)
            context.set_authorized(False)
            context.set_timestamp(timestamp_millis)

#------------------------------------------------------------------------------
# logout
#------------------------------------------------------------------------------
def logout(sid):
    return authmgr.logout(sid)

def build_logout_cookies():
    names = [websysconf.SESSION_COOKIE_NAME, 'ts']
    cookies = []
    for i in range(len(names)):
        name = names[i]
        cookie = build_cookie_for_clear(name)
        cookies.append({'Set-Cookie': cookie})
    return cookies

#------------------------------------------------------------------------------
# get ip addr
#------------------------------------------------------------------------------
def get_ip_addr():
    addr = util.get_ip_addr()
    return addr

#------------------------------------------------------------------------------
# get host name
#------------------------------------------------------------------------------
def get_host_name():
    if websysconf.USE_HOSTNAME:
        host = util.get_host_name()
    else:
        host = ''
    return host

#------------------------------------------------------------------------------
# get user agent
#------------------------------------------------------------------------------
def get_user_agent():
    return util.get_user_agent()

#------------------------------------------------------------------------------
# build session cookie
#------------------------------------------------------------------------------
def get_response_cookies(context):
    if context is None:
        return None

    if context.get_auth_type() == 'bearer':
        return None

    for_anonymous = True

    cookies = None
    session_info = context.get_session_info()
    if session_info is not None:
        sid = session_info['sid']
        uid = session_info['uid']

        if uid is not None:
            for_anonymous = False

        cookies = append_cookie(cookies, websysconf.SESSION_COOKIE_NAME, sid, for_anonymous)

    if for_anonymous:
        ts = context.get_timestamp()
        if ts is not None:
            sts = str(ts)
            cookies = append_cookie(cookies, 'ts', sts, for_anonymous)

    return cookies

def append_cookie(cookies, name, value, for_anonymous):
    if cookies is None:
        cookies = []

    if for_anonymous:
        max_age = sessionmgr.get_anonymous_session_period_sec()
        if max_age <= 0:
            return cookies
    else:
        max_age = sessionmgr.get_session_timeout_value()

    cookie = build_cookie_header_field(name, value, max_age)
    cookies.append(cookie)
    return cookies

def build_cookie_header_field(name, value, max_age):
    cookie = util.build_cookie(name, value, max_age=str(max_age), path='/', http_only=True)
    return {'Set-Cookie': cookie}

def build_cookie_for_clear(name):
    cookie = util.build_cookie_for_clear(name, path='/', http_only=True)
    return cookie

#------------------------------------------------------------------------------
# send response
#------------------------------------------------------------------------------
def send_response(result, type, headers=None, encoding=None, scramble=None, status=200):
    if scramble is None:
        scramble = g_http_scramble

    context = get_current_context_from_global()
    cookies = get_response_cookies(context)

    if cookies is not None:
        if headers is None:
            headers = []
        headers += cookies

    _send_response(result, type, headers, encoding, scramble, status=status)

def _send_response(result, type, headers=None, encoding=None, scramble=False, status=200):
    if type == 'application/json' and util.typename(result) != 'str':
        result = util.to_json(result)

    if type == 'text/html':
        content = result
    else:
        if scramble:
            content = xb64.encode(result, websysconf.SCRAMBLE_KEY_2)
            type = 'text/plain'
        else:
            content = result

    util.send_response(content, type, headers=headers, status=status)

#------------------------------------------------------------------------------
def send_result_json(status, body=None, headers=None, http_headers=None, scramble=None):
    result = util.build_result_object(status, body, headers)
    content = util.to_json(result)
    send_response(content, 'application/json', headers=http_headers, scramble=scramble)

#------------------------------------------------------------------------------
# Blue Screen
def blue_screen(msg=None):
    if msg is None:
        msg = 'FORBIDDEN'
    html = '''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="X-UA-Compatible" content="IE=Edge">
<title>ERROR</title>
<style>
body, pre {
  background: #fff;
  color: #000;
  font-size: 14px;
  font-family: Consolas;
}
</style>
</head>
<body>
<pre>''' + msg + '''</pre>
</body>
</html>'''
    send_response(html, 'text/html')

#------------------------------------------------------------------------------
# Auth Redirection
#
#    if context.is_authorized() or context.has_permission('privilege_name'):
#        websys.redirect_auth_screen('../')
#        return
#
def redirect_auth_screen(root_path=None):
    if root_path is None:
        global g_root_path
        root_path = g_root_path

    html = build_auth_redirection_screen(root_path)
    send_response(html, 'text/html')

#------------------------------------------------------------------------------
def build_auth_redirection_screen(root_path):
    libs_url = root_path + websysconf.LIBS_URL_PATH
    html = '<!DOCTYPE html>'
    html += '<html>'
    html += '<head>'
    html += '<meta charset="utf-8">'
    html += '<script src="' + libs_url + 'util.js"></script>'
    html += '<script src="' + root_path + 'websys/js.cgi"></script>'
    html += '<script>'
    html += 'websys.init(null, \'' + root_path + '\');'
    html += '$onLoad = function() {websys.authRedirection(location.href);};'
    html += '</script>'
    html += '</head>'
    html += '<body></body>'
    html += '</html>'
    return html

#------------------------------------------------------------------------------
def get_user_full_name(uid, default=None):
    user_full_name = default
    if default is None:
        user_full_name = uid
    user_info = usermgr.get_user_info(uid)
    if user_info is not None and 'full_name' in user_info:
        user_full_name = user_info['full_name']
    return user_full_name

def get_user_native_name(uid, default=None):
    user_native_name = default
    user_info = usermgr.get_user_info(uid)
    if user_info is not None and 'native_name' in user_info and user_info['native_name'] != '':
        user_native_name = user_info['native_name']
    return user_native_name

def get_user_kana_name(uid, default=None):
    user_kana_name = default
    user_info = usermgr.get_user_info(uid)
    if user_info is not None and 'kana_name' in user_info and user_info['kana_name'] != '':
        user_kana_name = user_info['kana_name']
    return user_kana_name

def get_user_localized_name(uid, default=None):
    user_localized_name = default
    user_info = usermgr.get_user_info(uid)
    if user_info is not None and 'localized_name' in user_info and user_info['localized_name'] != '':
        user_localized_name = user_info['localized_name']
    return user_localized_name

#------------------------------------------------------------------------------
def synchronize_start():
    return util.file_lock(LOCK_FILE_PATH, 15, 0.2)

def synchronize_end():
    util.file_unlock(LOCK_FILE_PATH)

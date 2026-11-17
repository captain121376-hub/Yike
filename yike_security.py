"""Keychain generic password storage. Never put secrets in process arguments."""
import Security
import Foundation

SERVICE = 'com.doublectrl.translator'
ACCOUNT = 'model-api-key'


class CredentialError(RuntimeError):
    pass


def query():
    return {Security.kSecClass: Security.kSecClassGenericPassword,
            Security.kSecAttrService: SERVICE, Security.kSecAttrAccount: ACCOUNT}


def read_key():
    status, value = Security.SecItemCopyMatching(
        {**query(), Security.kSecReturnData: True,
         Security.kSecMatchLimit: Security.kSecMatchLimitOne}, None)
    if status == Security.errSecItemNotFound:
        return ''
    if status != 0:
        raise CredentialError('无法读取钥匙串，请解锁登录钥匙串后重试。')
    return bytes(value).decode('utf-8')


def write_key(secret):
    data = Foundation.NSData.dataWithBytes_length_(secret.encode(), len(secret.encode()))
    status = Security.SecItemUpdate(query(), {Security.kSecValueData: data})
    if status == Security.errSecItemNotFound:
        status, _ = Security.SecItemAdd({**query(), Security.kSecValueData: data}, None)
    if status != 0 or read_key() != secret:
        raise CredentialError('钥匙串保存或回读失败；旧配置已保留。')

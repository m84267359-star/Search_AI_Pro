from .notification_storage import create_notification

def notify(user_id,title,message,notification_type='info'):
    """Create an in-app notification for a trusted user ID."""
    return create_notification(user_id,title,message,notification_type)

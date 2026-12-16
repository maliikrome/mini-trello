from django.apps import AppConfig

# a signal file does nothing itself , it must be imported by django at startupS
class AiConfig(AppConfig): #import Django’s app configuration class
    name = 'ai'            #tells Django this configuration belongs to the ai app

    def ready(self):  # djANGO CALLS this once when application starts
        # Importing the module registers the task/comment signal receivers.
        from . import signals  # noqa: F401

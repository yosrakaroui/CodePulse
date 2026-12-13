from rest_framework import serializers


class HealthCheckSerializer(serializers.Serializer):
    status = serializers.CharField()


class ReadinessChecksSerializer(serializers.Serializer):
    database = HealthCheckSerializer()
    redis = HealthCheckSerializer()
    sandbox = HealthCheckSerializer()


class HealthLiveSerializer(serializers.Serializer):
    status = serializers.CharField()
    version = serializers.CharField()


class HealthReadySerializer(serializers.Serializer):
    status = serializers.CharField()
    checks = ReadinessChecksSerializer()
    version = serializers.CharField()

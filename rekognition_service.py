"""
AWS Rekognition service for custom label detection and model management.
Handles all Rekognition operations including model lifecycle management.
"""
import boto3
from config import AWS_REGION, REKOGNITION_MODEL_ARN, REKOGNITION_PROJECT_ARN, PROCESSING_CONFIG

class RekognitionService:
    def __init__(self):
        self.client = boto3.client('rekognition', region_name=AWS_REGION)
        self.model_arn = REKOGNITION_MODEL_ARN
        self.project_arn = REKOGNITION_PROJECT_ARN

    def detect_custom_labels(self, image_bytes):
        """Detect custom labels in an image using the trained model"""
        response = self.client.detect_custom_labels(
            ProjectVersionArn=self.model_arn,
            Image={'Bytes': image_bytes},
            MinConfidence=PROCESSING_CONFIG['min_confidence']
        )
        return response['CustomLabels']

    def start_model(self):
        """Start the Rekognition custom model and wait for it to be running"""
        try:
            # Start the model
            response = self.client.start_project_version(
                ProjectVersionArn=self.model_arn,
                MinInferenceUnits=1  # Minimum units to start with
            )
            print(f"✅ Starting Rekognition model: {response['Status']}")
            
            # Wait for the model to be running using the built-in waiter
            print("⏳ Waiting for model to start (this may take several minutes)...")
            waiter = self.client.get_waiter('project_version_running')
            
            # Extract version name from model ARN
            model_arn_parts = self.model_arn.split('/')
            version_name = model_arn_parts[-2]  
            
            print(f"Model ARN: {self.model_arn}")
            print(f"Model ARN parts: {model_arn_parts}")
            print(f"Project ARN: {self.project_arn}")
            print(f"Version Name: {version_name}")
            
            waiter.wait(
                ProjectArn=self.project_arn,
                VersionNames=[version_name]
            )
            
            print("🎉 Rekognition model is now running!")
            return {
                'statusCode': 200,
                'status': 'RUNNING',
                'message': 'Rekognition model started successfully and is now running'
            }
            
        except Exception as e:
            print(f"❌ Error starting Rekognition model: {str(e)}")
            return {
                'statusCode': 500,
                'error': str(e),
                'message': 'Failed to start Rekognition model'
            }

    def stop_model(self):
        """Stop the Rekognition custom model"""
        try:
            # Stop the model
            response = self.client.stop_project_version(
                ProjectVersionArn=self.model_arn
            )
            print(f"✅ Stopping Rekognition model: {response['Status']}")
            return {
                'statusCode': 200,
                'status': response['Status'],
                'message': 'Rekognition model stop initiated'
            }
            
        except Exception as e:
            print(f"❌ Error stopping Rekognition model: {str(e)}")
            return {
                'statusCode': 500,
                'error': str(e),
                'message': 'Failed to stop Rekognition model'
            }

    def check_model_status(self):
        """Check the current status of the Rekognition model"""
        try:
            # Extract version name from model ARN
            model_arn_parts = self.model_arn.split('/')
            version_name = model_arn_parts[-2]   
            
            response = self.client.describe_project_versions(
                ProjectArn=self.project_arn,
                VersionNames=[version_name]
            )
            
            if response['ProjectVersionDescriptions']:
                status = response['ProjectVersionDescriptions'][0]['Status']
                print(f"🔍 Rekognition model status: {status}")
                return {
                    'statusCode': 200,
                    'status': status,
                    'is_running': status == 'RUNNING',
                    'message': f'Model status: {status}'
                }
            else:
                return {
                    'statusCode': 404,
                    'error': 'Model not found',
                    'message': 'Rekognition model not found'
                }
        except Exception as e:
            print(f"❌ Error checking Rekognition model status: {str(e)}")
            return {
                'statusCode': 500,
                'error': str(e),
                'message': 'Failed to check Rekognition model status'
            }

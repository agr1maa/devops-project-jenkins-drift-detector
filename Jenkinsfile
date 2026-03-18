pipeline {
    agent any

    environment {
        APP_NAME = 'jenkins-drift-detector'
        IMAGE    = "jenkins-drift-detector:${env.BUILD_NUMBER}"
    }

    stages {

        stage('Checkout') {
            steps {
                echo "Checking out source..."
                checkout scm
            }
        }

        stage('Install') {
            steps {
                sh '''
                    python3 -m venv .venv
                    .venv/bin/pip install -q -r requirements.txt
                '''
            }
        }

        stage('Test') {
            steps {
                sh '.venv/bin/python3 -m unittest tests/test_all.py -v'
            }
            post {
                always {
                    echo "Tests complete"
                }
            }
        }

        stage('Build Image') {
            steps {
                sh "docker build -t ${IMAGE} -t ${APP_NAME}:latest ."
            }
        }

        stage('Security Scan') {
            steps {
                sh """
                    if command -v trivy &>/dev/null; then
                        trivy image --exit-code 0 --severity HIGH,CRITICAL ${IMAGE}
                    else
                        echo 'trivy not installed — skipping'
                    fi
                """
            }
        }

        stage('Deploy') {
            steps {
                sh "docker-compose up -d --build"
                sleep 5
                sh "curl -f http://localhost:5000/health"
                echo "Deployed — http://localhost:5000"
            }
        }

    }

    post {
        success { echo "Pipeline passed — build #${env.BUILD_NUMBER}" }
        failure { echo "Pipeline FAILED — build #${env.BUILD_NUMBER}" }
        always  { sh "rm -rf .venv || true" }
    }
}

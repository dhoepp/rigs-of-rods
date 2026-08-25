#version 150

uniform sampler2D sampleTexture;

in vec4 outUV0;
in vec4 outColor;

out vec4 fragColor;

// Texturing fragment program for GLSL
void main()
{
	fragColor = outColor * textureLod(sampleTexture, outUV0.xy, 0);
}
